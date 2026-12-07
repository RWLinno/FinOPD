# Engineering validation — 2026-12-07

This is an engineering release, not a newly claimed paper result.

- Local Python 3.12 dependency lock recorded in `requirements.lock.txt`.
- 31 tests passed on both the local Mac and isolated Isaac runtime: deterministic rules, API contracts, streaming, concurrency,
  time cutoffs, mature-only memory, closed-session calendar handling, private
  factor redaction, forecast cutoff invariance, authentication, execution delay,
  entry and terminal-exit costs, and initial-loss drawdown.
- The same baseline ran in an isolated Isaac checkout (Python 3.12, pandas 2.3.2).
  All six CR/SR/MDD values matched the local run within 1e-9; the raw data SHA-256
  also matched. The local lock uses pandas 3.1.2.
- All six US symbols produced real-data briefs for the completed 2026-12-04
  session; all six also completed model-assisted analysis without fallback warnings.
  No news feed was supplied; that evidence remains explicitly absent.
- A Qwen3.5-9B + rank-16 candidate adapter ran on an Isaac L20 GPU.
  JPM live analysis completed with two model-backed analyst messages and no fallback
  warnings. Adapter SHA-256: `745c30a905fd6a4263e0d3bb59baa3f8015d8a3375e988d1e6e329f5ce1ccaec`.
  This verifies inference integration, not final-paper checkpoint provenance.
- Desktop and 390px mobile layouts, ticker and language switching, and the
  labelled synthetic example were checked in Edge.
- MCP registered `market_status` and `latest_briefs`; the calendar tool ran.
- Public-basic chronological momentum baseline, selected on 2023 and tested on
  2025, yielded CR/SR/MDD (% where applicable):

| Asset | CR | SR | MDD |
|---|---:|---:|---:|
| JPM | 23.795 | 1.449 | 12.797 |
| GS | 19.383 | 1.225 | 12.967 |
| JNJ | 32.323 | 2.215 | 8.732 |
| NVDA | 17.365 | 0.690 | 21.579 |
| CSCO | 16.211 | 1.004 | 10.973 |
| WMT | -7.353 | -0.602 | 13.915 |

These numbers are a separate, simple baseline. They do not validate the paper's
on-policy learning claim, the private factor library, or prospective profitability.
Saved outputs include data fingerprints, frozen selection settings, equity series
and comparison with buy-and-hold. The private input data is not redistributed.

The public `kdd` source contains real gradient-based OPD code. The research release
still needs a reconciled final training configuration, correct backbone/adapter
mapping and provenance from final checkpoints to paper metrics. No full 8-round
training reproduction or independent-seed robustness claim is made here.
