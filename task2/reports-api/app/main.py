from __future__ import annotations

import csv
import io
import os
from datetime import date, datetime, timedelta, timezone
from typing import Annotated

import clickhouse_connect
import jwt
from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from jwt import PyJWKClient

REALM_SUFFIX = "/realms/reports-realm"
INTERNAL_ISSUER_BASE = os.environ.get("KEYCLOAK_INTERNAL_ISSUER_BASE", "").rstrip("/")
CLICKHOUSE_HOST = os.environ.get("CLICKHOUSE_HOST", "localhost")
CLICKHOUSE_PORT = int(os.environ.get("CLICKHOUSE_PORT", "8123"))

_jwks_clients: dict[str, PyJWKClient] = {}


def _jwks_url_for_issuer(issuer: str) -> str:
    if INTERNAL_ISSUER_BASE:
        return f"{INTERNAL_ISSUER_BASE}/protocol/openid-connect/certs"
    return f"{issuer.rstrip('/')}/protocol/openid-connect/certs"


def _jwks_client(jwks_url: str) -> PyJWKClient:
    client = _jwks_clients.get(jwks_url)
    if client is None:
        client = PyJWKClient(jwks_url)
        _jwks_clients[jwks_url] = client
    return client


def _decode_token(token: str) -> dict:
    try:
        unverified = jwt.decode(token, options={"verify_signature": False})
        issuer = unverified.get("iss")
        if not issuer or not str(issuer).rstrip("/").endswith(REALM_SUFFIX):
            raise HTTPException(status_code=401, detail="Unsupported token issuer")

        jwks_url = _jwks_url_for_issuer(str(issuer))
        signing_key = _jwks_client(jwks_url).get_signing_key_from_jwt(token)
        return jwt.decode(
            token,
            signing_key.key,
            algorithms=["RS256"],
            issuer=issuer,
            options={"verify_aud": False},
        )
    except HTTPException:
        raise
    except jwt.exceptions.PyJWTError as exc:
        raise HTTPException(status_code=401, detail="Invalid or expired token") from exc


def _ch_client():
    return clickhouse_connect.get_client(
        host=CLICKHOUSE_HOST, port=CLICKHOUSE_PORT, database="bionic"
    )


def _read_watermark(client) -> datetime | None:
    result = client.query(
        "SELECT max_source_ts FROM bionic.etl_watermark ORDER BY pipeline_updated_at DESC LIMIT 1"
    )
    if not result.result_rows:
        return None
    return result.result_rows[0][0]


app = FastAPI(title="BionicPRO Reports API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/reports")
def download_report(
    authorization: Annotated[str | None, Header()] = None,
    date_from: Annotated[
        date | None, Query(alias="from", description="Inclusive start date (UTC day)")
    ] = None,
    date_to: Annotated[
        date | None, Query(alias="to", description="Inclusive end date (UTC day)")
    ] = None,
) -> StreamingResponse:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Missing Bearer token")

    token = authorization.split(" ", 1)[1].strip()
    claims = _decode_token(token)
    username = claims.get("preferred_username")
    if not username or not isinstance(username, str):
        raise HTTPException(
            status_code=403, detail="Token must include preferred_username for report scope"
        )

    ch = _ch_client()
    watermark = _read_watermark(ch)
    if watermark is None:
        raise HTTPException(
            status_code=503,
            detail="Report mart is not ready yet (Airflow watermark missing).",
        )

    wm_day = (
        watermark.date()
        if hasattr(watermark, "date")
        else datetime.fromisoformat(str(watermark)).date()
    )

    today = datetime.now(timezone.utc).date()
    eff_to = date_to or today
    eff_from = date_from or (eff_to - timedelta(days=365))

    if eff_from > eff_to:
        raise HTTPException(status_code=400, detail="from must be on or before to")

    clamped_to = min(eff_to, wm_day)
    if eff_from > clamped_to:
        eff_from = clamped_to

    result = ch.query(
        """
        SELECT
            username,
            report_date,
            events_count,
            avg_signal,
            crm_full_name,
            crm_email
        FROM bionic.report_mart
        WHERE username = {u:String}
          AND report_date >= {dfrom:Date}
          AND report_date <= {dto:Date}
        ORDER BY report_date
        """,
        parameters={"u": username, "dfrom": eff_from, "dto": clamped_to},
    )

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "username",
            "report_date",
            "events_count",
            "avg_signal",
            "crm_full_name",
            "crm_email",
        ]
    )
    for row in result.result_rows:
        writer.writerow(row)

    buf.seek(0)
    headers = {
        "X-Report-Available-Through": wm_day.isoformat(),
        "X-Report-Requested-To": eff_to.isoformat(),
        "X-Report-Clamped-To": clamped_to.isoformat(),
    }
    return StreamingResponse(
        iter([buf.getvalue().encode("utf-8-sig")]),
        media_type="text/csv; charset=utf-8",
        headers={
            **headers,
            "Content-Disposition": 'attachment; filename="prosthesis_usage_report.csv"',
        },
    )
