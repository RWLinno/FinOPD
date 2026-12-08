# FinOPD · Quantitative decision workspace

**[Open the workspace](https://rwlinno.github.io/FinOPD/)** — market charts,
full-universe screening, portfolio scenarios, agent research, factor evaluation
and macro/filing timelines. [Data, calculation and deployment notes](docs/workspace_v05.md).

A bilingual, API-backed US market workstation: searchable listed/OTC securities,
quotes, fundamentals, news, earnings, five-session numerical forecasts, grounded
Qwen specialist research, constrained portfolios and inspectable experiments.
Market forecasts come from the calculation service. Browser portfolio scenarios
recompute positions, fees and risk from the published historical series.

## Run

```bash
git clone --branch main https://github.com/RWLinno/FinOPD.git
cd FinOPD
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.lock.txt
.venv/bin/pip install -e . --no-deps
FINOPD_ENABLE_YFINANCE=1 .venv/bin/uvicorn finopd_studio.app:get_app --factory --host 127.0.0.1 --port 8765
```

Open `http://127.0.0.1:8765/market.html` for the market screener, watchlist, research
and durable scan queue. For portfolio construction use `/desk.html`. Set the universe, capital, current holdings,
position and volatility limits, then calculate. The service fits rolling models,
constructs correlated scenarios, solves a constrained convex program and runs a
cash/share execution ledger. Changing the inputs creates a new calculation.
Forecasts and simulated risks are estimates; the historical ledger remains separate.

Set `FINOPD_MARKET_CREDENTIALS` to a private JSON file containing `finnhub_api_key`
(or provide `FINNHUB_API_KEY` through your process environment). Finnhub supplies
the US directory, quotes, company profiles, metrics, news, earnings, analyst
consensus and insider transactions. Historical-candle entitlement is checked;
Yahoo Finance adjusted daily history is an explicitly labelled optional fallback.
The application automatically refreshes the watchlist after each completed US
session. Full-market scans are resumable, quota-aware jobs: directory size is
reported separately from current forecasts, stale results and failed symbols.
Raw prices and runtime results are not distributed. Data-source terms apply. A/HK profiles require local factors,
calendars, execution costs and trading rules before enablement.

```bash
.venv/bin/python scripts/quant_daily_worker.py
```

The worker checks every five minutes and refreshes the selected universe after a
new completed US session (20-minute post-close buffer, including early closes).
It retains the user's current-position inputs; it never assumes proposed trades
were executed. This is in-app delivery. External channels are not configured.
Keep the services running. The hosted workspace uses a persistent D1 job queue and
an outbound server agent; it does not need an inbound server port or a temporary
tunnel. See [deployment instructions](deploy/README.md).

## Calculation and models

- 20 causal public OHLCV features, optional private factor provider, train-only
  winsorization and standardization.
- Equal-weight ridge/gradient-boosted forecasts; individual or shared cross-asset
  fitting, selected using dated validation windows. Six-session label purge.
- Ledoit–Wolf covariance, synchronous five-session block scenarios, CVaR,
  turnover costs, concentration and ex-ante volatility constraints.
- A CLARABEL convex solve with explicit feasibility checks. Failed solves return
  cash and a failure status. Cash earns zero; shorting and leverage are disabled.
- Five-session historical rebalancing, next-close fills, drifting shares,
  transaction costs and final liquidation.

The Qwen3.5-9B LoRA policy uses anonymous market features and three exposure actions.
Its real action probabilities are shown as an advisory signal. It does not change
portfolio weights until a separate portfolio-level validation establishes benefit.
Training, validation selection and final test reporting are recorded separately;
no global or guaranteed performance claim is made.

```bash
# Install model dependencies in a separate GPU environment.
pip install '.[model]'
FINOPD_BASE_MODEL=/models/Qwen3.5-9B FINOPD_ADAPTER=/models/policy-adapter \
  python scripts/serve_policy.py
# Connect the workspace to this loopback server (or an SSH-forwarded equivalent).
export FINOPD_POLICY_URL=http://127.0.0.1:8768
```

The same server exposes `/v1/chat/completions` with the policy adapter disabled
for grounded research dialogue. Equity, news, quant, market-context and risk
specialists use actual current evidence and checked source identifiers. Qwen
reports do not override numerical forecasts or allocation constraints.

The old Qwen2.5-VL adapter is a separate legacy version. It is not a compatible
substitute for Qwen3.5-9B. Model artifacts and aggregate metrics are linked from
the [experiment registry](experiments/registry.json). The evaluated adapter is
[available on Hugging Face](https://huggingface.co/rwlinno/finopd-qwen3.5-9b-policy),
with its inference contract and complete aggregate evidence. It improves utility
against the base but does not beat the cash baseline, so the validation gate is false.

## Private factors

The public implementation runs with standard features. Set
`FINOPD_FACTOR_MANIFEST=/absolute/private/path/factors.jsonl` to use a private bank.
Keep it outside the checkout, web root and release archives. The service freezes
and hashes it at startup. Responses use opaque factor identifiers; names and
expressions are withheld. No proprietary formula bank or training episodes are
included. See [the provider contract](docs/private_factors.md).

## Memory, skills and MCP

SQLite retains directory projections, TTL provider caches, durable prioritized
jobs, watchlists and dated forecast snapshots. Forward outcomes enter memory only
after the next-close entry and five-session holding window have elapsed.
SQLite also retains legacy dated briefs and matured outcomes.
The quant workspace stores actual calculations, input hashes and parameters in
`runtime/`; experiment summaries live in `experiments/`.

`skills/daily-us-brief/SKILL.md` defines the evidence-based daily review. The optional
official MCP SDK exposes read-only `market_status`, `latest_portfolio`,
`model_experiments` and `latest_briefs`:

```bash
pip install '.[mcp]'
python -m finopd_studio.mcp_server
```

No MCP tool can read private formulas, execute shell commands or submit orders.
Client configuration is in `examples/mcp.json`. The hosted workspace also exposes
`screen_us_stocks`, `read_stock_evidence`, `request_stock_research`,
`read_research_job` and `market_coverage` through its authenticated `/mcp` endpoint.

## Reproduce and inspect

```bash
pytest -q
python scripts/quant_validation.py --data /private/us_dow30.csv \
  --private-factors /private/factors.jsonl
python scripts/training/build_policy_data.py --help
python scripts/training/train_policy.py --help
python scripts/training/evaluate_policy.py --help
```

Full method, experiment splits, measured outcomes and limitations are in
[the engineering record](docs/engineering_v03.md) and
[the all-market implementation record](docs/market_v04.md). Public users can reproduce the
basic calculations. Reproducing private-factor results requires the corresponding
private bank and price snapshot. All experiment launch commands are tracked in
`todo_exp.sh`; completed runs are commented only after checking their artifacts.

Bind to loopback by default. HTTPS deployments must authenticate the backend and
keep tokens in server-side secrets. `scripts/build_site_worker.mjs` embeds the UI
and D1 API; `scripts/site_engine_worker.py` claims jobs over authenticated outbound
HTTPS. `scripts/workspace_services.py` supervises the CPU services within one process
lifetime. Machine-reboot startup remains an operator deployment responsibility.
The public repository contains no runtime credentials, market snapshots or weights.

Component licenses remain in `LICENSE`; historical source provenance remains in
`CITATION.cff`. The prior research implementation is preserved on `kdd`.
