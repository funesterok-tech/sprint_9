# Задание 2 — сервис отчётов (BionicPRO)

В каталоге собраны артефакты: **архитектура (draw.io)**, **Airflow DAG**, **docker-compose** с демо-источниками (PostgreSQL как CRM + телеметрия), **ClickHouse** (OLAP-витрина), **Reports API** (`GET /reports`).

## Состав

| Путь | Назначение |
|------|------------|
| `architecture/bionicpro-reports.drawio` | Схема: фронт → Keycloak → API → ClickHouse; Airflow забирает CRM+телеметрию из PostgreSQL и обновляет витрину. |
| `airflow/dags/reports_mart_dag.py` | ETL: join `crm.clients` + `telemetry.events`, агрегаты по пользователю и дню → `bionic.report_mart`, watermark `bionic.etl_watermark`. Расписание: `@hourly`. |
| `init/postgres/01-init.sql` | Схемы CRM/телеметрия и сиды (пользователи `prothetic1`…`prothetic3`, как в `result/cloned/keycloak/realm-export.json`). |
| `init/clickhouse/01-init.sql` | Таблицы витрины и watermark. |
| `reports-api/` | FastAPI: проверка JWT Keycloak (JWKS), выборка **только по `preferred_username` из токена** (нельзя запросить чужой отчёт), чтение из ClickHouse, CSV. Период `?from=&to=` ограничивается датой watermark (заголовки `X-Report-*`). |
| `docker-compose.yaml` | Postgres, ClickHouse, Airflow (режим `standalone`), reports-api. |

## UI

Кнопка «Download Report» и вызов `GET /reports` уже есть в `result/cloned/frontend/src/components/ReportPage.tsx` (Bearer из Keycloak). Для работы укажите `REACT_APP_API_URL=http://localhost:8000` (как в `result/cloned/docker-compose.yaml`).

## Запуск

1. **Keycloak + фронт** (из клона курса):

   ```bash
   cd result/cloned
   docker compose up -d
   ```

2. **Данные, OLAP, Airflow, API** (этот каталог):

   ```bash
   cd result/task2
   docker compose up -d --build
   ```

3. Дождитесь первого успешного прогона DAG (или запустите вручную в UI Airflow): **http://localhost:8085** (логин/пароль см. в логах контейнера `airflow` после старта — `airflow standalone` создаёт администратора и пишет учётные данные в stdout).

4. Войдите в приложение пользователем **`prothetic1` / `prothetic123`**, скачайте отчёт. Пользователи без строк в витрине получат CSV только с заголовком.

## Переменные окружения API

| Переменная | По умолчанию | Описание |
|------------|--------------|----------|
| `KEYCLOAK_INTERNAL_ISSUER_BASE` | _(пусто)_ | База realm для загрузки JWKS из Docker (например `http://host.docker.internal:8080/realms/reports-realm`). Не подменяет `iss` в токене — проверка подписи и `issuer` остаются по данным из JWT. |
| `CLICKHOUSE_HOST` | `clickhouse` | Хост ClickHouse в docker-сети. |
| `CLICKHOUSE_PORT` | `8123` | HTTP-порт. |

## Проверка требований задания

- **Аутентификация**: без `Authorization: Bearer` → `401`.
- **Только свой отчёт**: идентификатор пользователя не принимается из query/body — только `preferred_username` из валидного JWT.
- **OLAP**: ответ строится запросом к `report_mart`, без тяжёлых агрегатов в API.
- **Данные «ещё не в OLAP»**: параметры `from`/`to` режутся по watermark; в заголовках ответа видно фактический верх периода.

## Примечание про Keycloak и Docker

Браузер получает токен с `iss` вида `http://localhost:8080/realms/reports-realm`. Контейнер API не может ходить за JWKS на `localhost` хоста, поэтому в compose задан `KEYCLOAK_INTERNAL_ISSUER_BASE` на `host.docker.internal`. Подпись проверяется теми же ключами, `iss` в `jwt.decode` берётся из токена.
