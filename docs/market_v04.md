# All-market implementation record · 2026-12-07

## Scope and sources

The live Finnhub US directory returned 31,154 securities, classified as 21,779
stocks (including ADR/REIT/OTC), 6,715 ETPs and other instruments. These are
provider-directory counts, not an independently audited list of all active
tradable securities and not counts of completed predictions. Listings may be
inactive, duplicated economically, inaccessible under a plan or lack history.
A keyless Nasdaq Trader fallback covers listed securities only, not OTC.

Quote, profile, metric, news, recommendation, earnings and insider-transaction
endpoints returned HTTP 200. Historical candles returned HTTP 403 under the
provided entitlement. The adapter caches this denial and uses explicitly labelled
Yahoo adjusted daily prices when enabled. It never fabricates OHLCV. Finnhub daily
candles adjust for splits; Yahoo's auto-adjusted prices also reflect dividends.
Each response keeps separate quote time, historical session and source provenance.

Sources: [Finnhub API](https://finnhub.io/docs/api),
[Nasdaq directory definitions](https://www.nasdaqtrader.com/trader.aspx?id=symboldirdefs).

## Durable calculations and research

- SQLite WAL stores provider TTL caches, directory records, forecasts, watchlists,
  jobs, publication deltas and forward outcomes. Research has a dedicated worker;
  single-stock refreshes take priority over full-market scan steps.
- Full-market scans snapshot the stock list, process one symbol per queue turn,
  preserve the cursor and resume after restart. Provider throttling defers work.
  Listed stocks run before OTC. Starting a full scan also enables a new pass after
  subsequent completed sessions; cancelling a full scan disables that renewal. All-market means capability and requested scope;
  the UI reports the actually completed subset, with stale and failed statuses.
- Numerical forecasts use causal public features and an optional private bank,
  six-session purged rolling ridge/HGB fits and empirical residual ranges. There
  are no fixed tickers or hard-coded outcome numbers. Insufficient history yields
  a labelled shrinkage prior with zero validation observations, or no forecast.
- The five-session target is close(t+6)/close(t+1)-1. Predictions enter forward
  memory at creation; actual outcomes are populated only after both prices exist.
  Positive historical IC alone is not evidence of deployable profitability.
- SPY/QQQ calculations supply available broad-market context. They are proxies,
  not an inflation, interest-rate or macroeconomic forecasting system.
- Actual Qwen3.5-9B calls produce equity, news, quant, market-context and risk
  reports. The exposure-policy adapter is disabled for dialogue. Numerical output
  remains unchanged. Evidence is bounded by fields/rows rather than truncating
  JSON; reports with missing/unknown source IDs are withheld. Citation-ID checking
  does not independently establish factual correctness of every generated claim.
  A conservative semantic check also withholds unsupported confidence-interval
  and statistical-significance assertions. Three sections in the initial AAPL/MSFT
  review were withheld; the numerical overview remains available. This heuristic
  is not a comprehensive fact checker.
- Site D1 stores directory/detail projections and cloud jobs. An outbound bridge
  publishes bounded incremental batches. Credentials and private factor formulas
  stay on the computation host; no raw private bank is sent to D1 or the browser.

## Comparison target

The [current TradingAgents README](https://github.com/TauricResearch/TradingAgents/blob/main/README.md)
(updated November 24, 2026 when checked) describes equity, macro, quant and risk
specialists, data tools, valuation/filing skills, sessions, cited reports and exports.
The comparison is to that current product, not only its original demonstration.

| Capability | This iteration | Comparison limit |
|---|---|---|
| Full-market navigation | Search, exchange/type filters, watchlist, pagination | Count of predictions is shown separately |
| Computation | Rolling fits, empirical intervals, diagnostics, constrained allocation | No claim of better investment returns |
| Research | Five actual Qwen specialists, questions, evidence, JSON export | No controlled reasoning-quality comparison |
| Operations | Resume/cancel/priorities, TTL caches, provider entitlement, cloud jobs | Host must remain awake and connected |
| Agent integration | Authenticated MCP tools and persisted forecast outcomes | Does not execute brokerage orders |
| Macro/filings/valuation | Available company metrics and SPY/QQQ context | No SEC filing retrieval, full DCF or macro-series parity claim |

This supplies a broader integrated numerical market-workstation workflow. It does
not establish overall superiority to TradingAgents across all features or models.

## The −11.33% result

`experiments/drawdown_attribution.json` replays the previously stored six-stock
cash/share ledger and reconciles the original result within 1e-9. It reports
−11.3302455% net, −10.0216869 percentage points gross asset P&L and 1.3085586 points
fees. NVDA contributes −6.6740024 points and GS −3.1976995 points net. The benchmark
returns −6.4692863%, so this development window underperforms by 4.8609592 points.
It is neither a live account return nor the Qwen policy's portfolio performance.
The Qwen advisory probabilities did not control those weights.

Reproduce from the private cached input and original stored calculation with
`scripts/explain_drawdown.py`. Expanding the universe does not erase that failure
or establish a profitable strategy; new quality and deployment gates remain visible.

## Run and verify

Use the existing locked Python environment, `.env.example` and `README.md`.
Configure the Finnhub credential server-side. Start the API; its lifecycle starts
market workers and session-aware watchlist refresh. `scripts/workspace_services.py`
also supervises daily portfolio updates, model forwarding and optional hosted
bridges. Machine reboot/autostart is not configured by this code.

`pytest -q` covers 47 checks at acceptance, including API lifecycle, durable
priority/resume/cancellation, provider redirect credential stripping, entitlement
caching, rate limits, query escaping and outcome maturity. `node
tests/test_market_worker.mjs` verifies the actual generated migrations and D1 API
through SQLite, including MCP and cancellation races. Runtime measurements and
coverage counts are saved in the private runtime acceptance record; they change
as scan jobs progress.

Public aggregate evidence is in `experiments/market_v04_acceptance.json`.
Raw market records, research responses and checkpoints remain outside Git.
The hosted MCP server and private plugin are registered; the current chat did not
load its newly installed tools. OAuth client invocation is therefore not claimed
as verified. The platform correctly rejects a regular Site bypass token at `/mcp`.
