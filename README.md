# FinOPD · Research workspace

A US equity research desk with dated price evidence, an explicit basic factor
policy, model-assisted agent analysis, an empirical forecast range and time-safe
memory. Includes a bilingual landing page and responsive interactive workspace.

This `main` branch is the engineering iteration. `kdd` retains the prior research
code. Exact reproduction of the accepted paper's performance is **not yet verified**.
The statistical forecast and public-basic policy are engineering baselines, not
the paper's reported FinOPD results. No brokerage orders are placed.

## Run

```bash
git clone --branch main https://github.com/RWLinno/FinOPD.git
cd FinOPD
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.lock.txt
.venv/bin/pip install -e . --no-deps
FINOPD_ENABLE_YFINANCE=1 .venv/bin/uvicorn finopd_studio.app:get_app --factory --host 127.0.0.1 --port 8765
```

Open `http://127.0.0.1:8765/desk.html` for the research desk, `/` for the landing page.
Choose a ticker and **Update brief**. Public Yahoo Finance data is fetched on demand
for research; source terms apply and no real market-data snapshots are distributed.
Offline synthetic examples are explicitly labelled and have no market meaning.

```bash
FINOPD_ENABLE_YFINANCE=1 .venv/bin/python scripts/daily_brief.py
FINOPD_ENABLE_YFINANCE=1 .venv/bin/python scripts/brief_worker.py
```

The worker saves one brief per ticker and completed session to `runtime/briefs.sqlite3`.
It waits until 20 minutes after the US close, including early-close days, and skips
already completed sessions. This is **in-app delivery**. External delivery is not
configured. Default watchlist: JPM, GS, JNJ, NVDA, CSCO, WMT. A-share and Hong Kong
profiles remain disabled until their factors, calendars, costs and trading rules
are validated.

With a working model endpoint, set `FINOPD_DAILY_MODE=live` for the worker.
Failed model calls remain visible as basic reports and retry after 15 minutes.
Keep the worker, market-data connection and model endpoint running for daily delivery;
the static hosted preview does not run background jobs or connect to a local GPU.

## Models and private factors

`FINOPD_LLM_BASE_URL`, `FINOPD_LLM_MODEL`, and optionally `FINOPD_LLM_API_KEY` connect
an OpenAI-compatible server. Live mode is unavailable without configuration; a failed
agent refinement is explicitly reported and retains the basic result. The report's
`model_used` is true only after an actual successful model response.

`scripts/serve_model.py` loads an operator-specified local base and PEFT adapter on
one GPU and binds only to loopback. Set `FINOPD_BASE_MODEL`, `FINOPD_ADAPTER` and
`CUDA_VISIBLE_DEVICES`. Install the optional `model` dependencies separately.
The adapter SHA-256 is served by `/v1/models`. Candidate checkpoints must not be
described as final paper checkpoints without provenance validation.

Only six standard, equal-weight US factors are included. Set
`FINOPD_FACTOR_MANIFEST=/absolute/private/path/factors.jsonl` for an owner-managed
provider. This file must be outside the checkout, web root and release archives.
Its contents are frozen at service startup and fingerprinted. Private names and
expressions are replaced with opaque IDs and `withheld` in responses. See
[the provider contract](docs/private_factors.md).

The original Hugging Face `rwlinno/finopd_ckpts` revision
`72419c21d14f4ec803c26f53445ad5ca76927305` contains a Qwen2.5-VL-7B r16 adapter. It is
not interchangeable with the Qwen3.5-9B decision-model adapter. Its factor file was
already public; this release does not redistribute it.

## Memory, skills and MCP

- SQLite retains actual dated briefs. Only outcomes that have matured before the
  next decision enter memory; no future observations are admitted.
- `skills/daily-us-brief/SKILL.md` defines an evidence-based briefing workflow.
- `.venv/bin/python -m finopd_studio.mcp_server` exposes `market_status` and
  `latest_briefs` through the official MCP Python SDK's v1 compatibility line.
  Both tools are read-only; neither can access factor source, run shell commands
  or submit orders. An example client configuration is in `examples/mcp.json`.

## Validation and reproducibility

```bash
.venv/bin/pytest -q
.venv/bin/python scripts/evaluate_us.py --data /your/private/us_dow30.csv
```

The evaluation script locks the six assets and selects a simple momentum threshold
on **2023 only**, then evaluates **2025**. It uses adjusted prices, close-t signals
executed at close t+1, 12.5 bps per unit turnover, and terminal liquidation. Metrics
include CR, SR, MDD and annualized Calmar. Its output is a new engineering baseline,
not a reconstruction of Table 1 and not evidence that this policy dominates others.

Tests cover time cutoffs, calendar holidays/early closes, deterministic decisions,
private-source redaction, memory maturity, forecast cutoff invariance, execution
costs, API authorization, concurrency and explicit model failures. See
[release validation](docs/validation.md) for measured results and limitations.

Bind to loopback by default. For remote access use an SSH tunnel; if deploying behind
HTTPS, configure `FINOPD_API_TOKEN` and an authenticated reverse proxy. Never commit
credentials, runtime reports, raw market data or model weights.

## Research

**FinOPD: On-Policy Distillation for Self-Evolving Financial Multi-Agent Systems**
— Weilin Ruan, Yiyao Peng, Ziyu Zhou, Songning Lai, Fan Liu, Yuxuan Liang, James Cheng.
KDD 2027, AI for Sciences Track. DOI: https://doi.org/10.1145/3862868.3871630

The vendored rule-based components derive from FinOPD/FinVL (MIT). The model base
and adapter retain their respective licenses. See `LICENSE` and `CITATION.cff`.
