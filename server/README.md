# TMS local API (`server/`)

Express server for local development of the TMS (Aurora `tms_olo`): `/api/data/*`,
auth and operational context (`tms-*.mjs`).

**eFlow is not read here.** eFlow is never queried by SQL: reads and writes go only through
the ePRAC REST API (`backend/common-services/layers/tms_common/tms_common/eflow_api.py`).
Trips and eFlow catalogs (`/api/viajes*`, `/api/catalogos/*`) are served by the `eflow`
stack from packaged data (`backend/eflow`); locally run `backend/local/serve.py`.

## Run it

1. `cp .env.example .env.local` and fill the `TMS_DB_*` values. `.env.local` is gitignored.
2. `pnpm install`
3. `pnpm server` → `TMS API on http://127.0.0.1:4000`

Change the port with `EFLOW_API_PORT` and the bind address with `EFLOW_API_HOST` in `.env.local`.
`GET /api/health` returns `{ ok: true }`.
