# PKCE (Authorization Code + S256) — что поменяли

## Фронтенд

Файл: `result/cloned/frontend/src/App.tsx`

- В `ReactKeycloakProvider` добавлен `initOptions.pkceMethod = 'S256'`.

## Keycloak

Файл: `result/cloned/keycloak/realm-export.json`

Клиент `reports-frontend`:

- `standardFlowEnabled: true`
- `implicitFlowEnabled: false`
- `directAccessGrantsEnabled: false`
- `attributes.pkce.code.challenge.method: "S256"`

