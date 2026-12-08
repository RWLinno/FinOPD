# Quantitative decision workspace v0.5

Public workspace: https://rwlinno.github.io/FinOPD/

The interface supports English and Chinese, full-directory screening, saved watchlists, stock research, historical performance comparisons, portfolio calculations, earnings and valuation scenarios, macro charts, SEC filing links, agent roles and factor evaluation records. It uses real calculations and retained observation dates. Heavy research jobs open the authenticated research desk. GitHub Pages does not receive a model credential or private factor expression.

## Data and calculations

`scripts/export_public_workspace.py` makes an allowlisted projection from the local WAL database: current numerical forecast summaries, the security directory, 41 selected price histories, selected fundamental fields, source links and three retained evaluation curves. It excludes prompts, generated report bodies, article bodies, factor expressions, training episodes, credentials and job payloads. It does not export the original private snapshots wholesale.

`scripts/refresh_public_context.py` fetches six FRED series and up to five SEC 10-K/10-Q/8-K filing records for each of twelve companies. FRED ZIP downloads with mixed-frequency CSV members are supported. Missing observations and future dates are excluded. Failed sources retain their prior data and observation dates. The same context can be read by the market/risk research agents, with source IDs G1 and S1. Filing metadata is not a substitute for reading a filing's full content.

`pages/math.mjs` implements fee-aware next-close share/cash accounting, 21-session rebalancing, equal/risk/trend/manual allocation, causal volatility estimates, a 40% position cap, historical block stress scenarios, correlations, monthly returns and a three-year EPS/P-E valuation scenario. Risk weights at an observation cannot see later prices. The portfolio sandbox is a historical scenario for the user's selected universe, not a newly held-out FinOPD experiment.

The retained FinOPD records include both the positive historical evaluation and the negative recent development window. The language-model exposure adapter remains separately evaluated; it is not falsely credited with numerical-portfolio returns. The complete registry and model evaluation remain available.

## Updating and publishing

Run from the repository root with the local market engine available:

```bash
python scripts/export_public_workspace.py --factor-selection /path/to/private/selection-metadata.json
python scripts/refresh_public_context.py
node tests/test_workspace_math.mjs
python -m pytest -q tests/test_public_workspace.py
```

Review the exact public projection before committing `pages/data/`. Push to main to deploy. The Pages workflow refreshes at 22:30 UTC Monday–Friday (06:30 Hong Kong the following day), and runs calculation checks before deployment. `refresh_public_market.py` reads the private desk using a GitHub repository secret, fetches the directory and selected company evidence, and applies the same allowlist. It makes GET requests only, rejects redirects, and never prints credentials or raw reports. The secret is not included in the Pages artifact. SEC/FRED use credential-free government sources. Market/model projections retain their own publication time; macro refreshes do not change that timestamp. If a source fails, the checked-in snapshot remains available with its original observation dates.

## Verification

- Calculation checks cover no-lookahead weights, next-close entry, transaction fees, concentration/leverage, deterministic stress samples, valuation and monthly compounding.
- Python checks cover publication allowlists, source date handling, filing URLs and exact equality with previously verified experiment metrics.
- Browser acceptance covers desktop/mobile layout, company drilldown, period selection, all-market search, allocation changes, valuation controls, bilingual navigation, persistence and public deployment.

Design references are documented in `workspace_v05_design.md`. The implementation uses independent HTML/CSS/JS and does not copy a third-party application layer.
