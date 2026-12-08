# FinOPD workspace v0.5

## Direction

A US equity decision desk: the opening view is a working market canvas, with a price chart connected to specialist evidence and a compact portfolio ledger. Coinbase supplies the legible blue/white hierarchy; Kraken supplies the density of useful trading information. Neither brand's UI or copy is copied.

Palette: canvas `#f3f6fa`, paper `#ffffff`, ink `#14243a`, blue `#245bdb`, gain `#087e63`, loss `#c44951`. DM Sans for navigation and prose; IBM Plex Sans for tabular financial figures. Left-aligned content; chart labels use actual units and dates.

```
FinOPD | US equities       Search securities      Snapshot date    EN/中文
       | Overview / Markets / Portfolio / Agents / Factor lab / Macro
       | market context strip
       | Price + forecast chart (2/3)     | thesis / risk / evidence (1/3)
       | cross-market heatmap            | allocation and risk
       | return curve + monthly returns | specialist research trail
```

The signature element is the connection between one selected stock's market chart, five real specialist roles, and the evolving factor pipeline. Tables, small multiples and benchmark comparisons carry the remaining information. Rounded corners distinguish controls from larger workspace regions; no repeated promotional card grid, animated fake market tape, giant profit claim or decorative gradient.

## Review against the brief

Replaced the initial generic landing-page direction with a chart-first application. The public view supports real filtering, saved watchlists, instrument drilldown, portfolio/risk calculations, performance-window comparison and exports. The research desk runs the authenticated model workflow. All returns retain dates, benchmark and fees; profitable and losing evaluations appear together. Factor expressions and secrets remain on the backend. The published projection contains only explicitly selected derived aggregates and chart series, not the private library, training episodes or raw news bodies.

## Data and behavior

- Current local Finnhub/Yahoo calculations feed a sanitized publication projection. Per-stock model summaries and benchmark histories have individual observation dates; coverage never means completed predictions for every security.
- SEC submissions supply filing timelines; FRED supplies rates, yield spread, volatility, inflation and employment context. Every source retains its date and source link.
- Qwen3.5-9B specialist reports and separately evaluated exposure adapter retain distinct roles. Numerical portfolio results are not attributed to an inactive LLM policy.
- GitHub Pages uses relative paths and a daily refresh of public macro/SEC data. Heavy model jobs open the authenticated research desk; secrets never enter a browser bundle.
- Portfolio sandbox is a recomputed, next-close, fee-aware historical allocation, clearly labeled separately from the saved FinOPD model runs.

## Acceptance

Verify calculation invariants and snapshot allowlists; test filter, chart periods, watchlist persistence, portfolio changes, export, keyboard dialog, English/Chinese, mobile and Pages base path. Run the existing Python suite for backend changes. Publish main, verify Pages deployment and rendered public URL, then move to the existing separate CR/arXiv revision.

## References checked 2026-12-08

- https://github.com/TauricResearch/TradingAgents : specialist equity/macro/quant/risk agents, data and compute tools, skills and cited research.
- https://github.com/hsliuping/TradingAgents-CN : unified assistant, screening, watchlists, paper trading, skill/memory and report export. These are reference implementations; public repository popularity does not establish user dependence or investment performance.
- https://www.sec.gov/search-filings/edgar-application-programming-interfaces
- https://fred.stlouisfed.org/help/graphs/share-my-fred-graph/export-options
