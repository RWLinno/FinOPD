# US market workspace, 2026-12-07

The product starts from the current US symbol directory, not a paper universe.
A persistent queue separates whole-universe coverage from expensive on-demand research.
Every quote, forecast and source has its own timestamp, provider and availability.
The product never labels an uncomputed symbol as predicted.

The current TradingAgents main README (updated 2026-11-24) describes equity, macro,
quant and risk specialists, citations, financial-data tools, skills, sessions and exports.
This is the comparison target, rather than its original 2024 six-agent demo.
The implemented work includes a searchable full-market screener, measured forecast
coverage, resumable scans, numerical forecast validation, portfolio constraints,
forward prediction outcome tracking and linked evidence. Feature breadth does not
establish superior investment performance or superior language-model reasoning.

Implementation: Finnhub quotes, directory, fundamentals, news, earnings and consensus;
permission-aware candle adapter plus explicit alternate adjusted-price history;
SQLite jobs/cache/watchlists/forecast snapshots; stock research over computed tools
and a real Qwen3.5 model; hosted D1 directory/detail projections and job transport.
Private factors stay local. No model or market credentials enter the browser.

Design keeps the existing navy/white FinOPD identity, improves reading sizes, and uses
a dense market table plus a large evidence-led detail surface. Main flow: find market
opportunities, inspect evidence, compare risk, then transfer a selected watchlist to
the portfolio workspace. No paper promotion or author signature is introduced.

Sources: https://github.com/TauricResearch/TradingAgents/blob/main/README.md
https://finnhub.io/docs/api
https://www.nasdaqtrader.com/trader.aspx?id=symboldirdefs

Verified Finnhub key: quotes, profiles, metrics, news, recommendations, earnings and insider transactions return HTTP 200. Historical candles return HTTP 403 (not entitled). Symbol directory redirects to a provider download; custom credential headers must not follow cross-origin redirects. Historical prices therefore require an explicit alternative provider, labelled separately.
