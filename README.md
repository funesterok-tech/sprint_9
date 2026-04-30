# Sprint 9 — проверка задания 1 и 2

Ниже — пошаговая инструкция, как поднять сервисы и проверить работоспособность **задания 1** и **задания 2**.

---

## Требования

- Docker Desktop (Docker Engine + Docker Compose v2)
- Свободные порты на хосте:
  - `3000` (frontend)
  - `8080` (Keycloak)
  - `5433` (Postgres для Keycloak)
  - `8000` (reports-api)
  - `8123`, `9000` (ClickHouse)
  - `5434` (Postgres для источников)
  - `8085` (Airflow UI)

---

## Задание 1 — Keycloak + Frontend

### 1) Добавить env-файл для фронта

Перед запуском необходимо создать файл:
- `cloned/frontend/.env` (именно по этому пути)

Содержимое:

```env
REACT_APP_API_URL=http://localhost:8000
REACT_APP_KEYCLOAK_URL=http://localhost:8080
REACT_APP_KEYCLOAK_REALM=reports-realm
REACT_APP_KEYCLOAK_CLIENT_ID=reports-frontend
```

### 2) Поднять сервисы задания 1

Из корня проекта:

```bash
docker compose -f ./cloned/docker-compose.yaml up -d --build
```

Проверить статус:

```bash
docker compose -f ./cloned/docker-compose.yaml ps
```

Ожидаемо:
- `keycloak_db` — **healthy**
- `keycloak` — **healthy**
- `frontend` — **Up**

### 3) Проверить Keycloak

- **Keycloak**: `http://localhost:8080`
- Вход в админку:
  - **realm**: `master`
  - **login / password**: `admin` / `admin`

### 4) Проверить авторизацию во фронте

- **Frontend**: `http://localhost:3000`
- Нажать **Login**
- Пользователи (realm `reports-realm`):
  - `user1` / `password123`
  - `user2` / `password123`
  - `admin1` / `admin123`
  - `prothetic1` / `prothetic123`
  - `prothetic2` / `prothetic123`
  - `prothetic3` / `prothetic123`

Ожидаемо: после логина возвращает на страницу с кнопкой **Download Report**.

---

## Задание 2 — Reports API + ClickHouse + Airflow + выгрузка CSV

Важно: `reports-api` валидирует токены через Keycloak, поэтому **сначала должно быть поднято задание 1** (Keycloak доступен).

### 1) Поднять сервисы задания 2

```bash
docker compose -f ./task2/docker-compose.yaml up -d --build
```

Примечание:
- `reports-api` может **подняться не сразу** — он ждёт готовности ClickHouse и выполнения одноразового init-сервиса `clickhouse-init`.
- Если после запуска `http://localhost:8000/health` ещё недоступен, подожди 10–30 секунд и проверь статусы:

```bash
docker compose -f ./task2/docker-compose.yaml ps
```

Проверить статус:

```bash
docker compose -f ./task2/docker-compose.yaml ps
```

### 2) Быстрые health-check’и

- Reports API: `http://localhost:8000/health` → должен вернуть `{"status":"ok"}`
- ClickHouse: `http://localhost:8123/ping` → должен вернуть `Ok.`
- Airflow UI: `http://localhost:8085` → должен отображаться DAG `bionic_report_mart`

### 3) Проверить, что ETL (Airflow DAG) наполнил витрину

Смысл DAG:
- берёт демо-данные из Postgres (`crm.clients` + `telemetry.events`)
- агрегирует и пишет в ClickHouse витрину `bionic.report_mart`
- пишет watermark в `bionic.etl_watermark`

Если витрина/водяной знак не заполнены, выгрузка может быть пустой или API может сообщать, что mart не готов.

Примечание по инициализации ClickHouse:
- при старте задания 2 автоматически выполняется init SQL (`./task2/init/clickhouse/01-init.sql`) через одноразовый сервис `clickhouse-init`,
  который создаёт БД `bionic` и таблицы витрины.

### 4) Скачать CSV из фронта

1) Открыть `http://localhost:3000`
2) Залогиниться
3) Нажать **Download Report**

Ожидаемый CSV:
- колонки: `username, report_date, events_count, avg_signal, crm_full_name, crm_email`
- строки появляются **для пользователя, под которым выполнен логин**

Примечание по демо-данным:
- В сид-данных Postgres (источники для ETL) подготовлены данные под пользователей `prothetic1..3`,
  поэтому для проверки наполненного CSV проще логиниться как:
  - `prothetic1` / `prothetic123` (или `prothetic2/3`)

---

## Полный “reset” (если нужно поднять всё с нуля)

Остановить оба стека и удалить volumes:

```bash
docker compose -f task2/docker-compose.yaml down -v
docker compose -f cloned/docker-compose.yaml down -v
```

Поднять заново в порядке:
1) `cloned`
2) `task2`
