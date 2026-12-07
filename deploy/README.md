# Hosted workspace and outbound calculation agent

The private hosted Worker serves the UI and an authenticated persistent D1 queue.
The calculation server initiates outbound HTTPS connections; no SSH/HTTP tunnel
or public inbound port is required. Browser requests never receive backend secrets.

## Build and database

```bash
node scripts/build_site_worker.mjs web dist/server/index.js
node deploy/worker-api.test.mjs
```

The deployment archive must contain `.openai/hosting.json` with the selected Site
project ID and `"d1":"DB"`, plus `server/index.js`. Use the Sites deployment workflow
to package and publish the configured project without changing its audience.
`deploy/db/schema.ts` and `deploy/drizzle/` contain the schema and generated migration
history. Copy them to the Site source root. Generate new migrations through
`npm run db:generate` from the directory containing `deploy/package.json` and
`drizzle.config.ts`; do not hand-edit an already applied migration.

Worker secret: `FINOPD_BACKEND_TOKEN`. The calculation server reads a separate
mode-600 credential file outside the public checkout:

```json
{"backend_token":"<same backend secret>","site_token":"<Sites dispatch bearer token>"}
```

The Site token is sent only in `OAI-Sites-Authorization` on outbound server requests.
Do not put either value in frontend assets, logs, Git or model repositories.
The public Worker routes remain protected by the Site's owner-only access policy.

## Calculation server

Install CPU dependencies separately from the GPU model environment. Run from the
repository root with a clean, valid network environment. Inherited proxy settings
must refer to a reachable proxy; do not disable certificate validation.

```bash
export FINOPD_ENABLE_YFINANCE=1
export FINOPD_FACTOR_MANIFEST=/private/factors.jsonl
export FINOPD_POLICY_URL=http://127.0.0.1:8768
export FINOPD_SITE_URL=https://your-site.chatgpt.site
export FINOPD_SITE_CREDENTIALS=/private/site_credentials.json
export OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 MKL_NUM_THREADS=2
nohup python -u scripts/workspace_services.py > runtime/services.log 2>&1 &
```

For a model hosted on an SSH-accessible server, set `FINOPD_POLICY_SSH_HOST`
to your existing SSH alias and `FINOPD_POLICY_URL=http://127.0.0.1:18768`. The
supervisor then maintains a loopback-only SSH forward with keepalives.

Create `runtime/` before shell redirection. The supervisor owns only its API,
daily-refresh and outbound-agent child processes. It restarts children after exit,
uses an exclusive checkout lock, and terminates only those children on shutdown.
It does not configure operating-system reboot startup. Run the model server in its
own GPU environment using `scripts/serve_policy.py`; if unavailable, numerical
forecasts still work and policy status reports unavailable.

The outbound agent polls every five seconds, synchronizes actual result snapshots
and experiment summaries, and claims one queued calculation. The Worker requires a
heartbeat within 90 seconds before accepting work, rejects concurrent jobs, and
expires jobs after 30 minutes. The daily worker refreshes after each newly completed
US session. Last completed results remain readable while the engine is offline.
External push channels and brokerage execution are not configured.

## Acceptance and operation

Check `runtime/services.json` for owned PIDs, `api.log`, `daily.log`, and `site.log`
for service state, and `quant_latest.json` for the latest complete result. A working
`/v1/quant/status` alone is insufficient: submit a parameter change, wait for the
hosted job to complete, then inspect its parameters, calculation ID, source session,
solver status and policy adapter SHA. Confirm new market-data retrieval separately
from computations over cached prices. Do not treat a cached replay as fresh data.

The platform stores public-feature diagnostics and calculated results, not private
factor formulas. The private factor bank, market cache and episode predictions stay
on the calculation server. Daily market availability still depends on the data
provider; network/data failures remain visible rather than being replaced with
synthetic values.

## All-market research extension

The market API uses `market_entities` and `market_jobs`, introduced by the generated
`0001_cute_paladin.sql` migration. Keep applied migration history immutable.
`market_cloud_worker.py` publishes incremental directory/detail changes from the
local SQLite store and transports research jobs. It uses the same private bridge
credentials as the portfolio worker. The supervisor starts both bridges.

The Worker exposes `/v1/market/*` and authenticated Site `/mcp` tools. Keep the
current Site audience unchanged; do not expose the loopback computation API.
`FINOPD_MARKET_CREDENTIALS` is the local private JSON credential-file path, not a
Worker or browser setting. The Site receives calculation results and provenance,
not the Finnhub key or private factor formulas. Queue progress persists across
restarts, but new data and model jobs require a running computation host.
