# Quant workspace engineering record — 2026-12-07

## Calculation contract

Inputs are a US equity universe, capital, current weights, per-name cap, annualized
volatility limit, risk aversion, one-way transaction cost and simulation count.
The default universe is JPM, GS, JNJ, NVDA, CSCO and WMT. No result is embedded in
the client. A completed calculation preserves its source session, input hashes,
parameters, engine version, model identity and actual runtime. The UI distinguishes
pending parameter changes from the previously completed result.

Twenty causal public OHLCV features cover momentum, volatility, volume, drawdown,
range and mean-reversion statistics. The optional private provider evaluates a
restricted factor DSL. Its expressions and descriptive names remain on the server;
responses contain opaque identifiers. The deployed eight-factor bank was selected
from candidate formulas using only data through 2022-12-31. The source bank and
selection audit are private; the public registry records its hash.

The forecast target observes close t, enters at close t+1 and exits at close t+6.
Both ridge and histogram gradient boosting contribute 50%. The latest 500 matured
rows per asset are eligible. Each rolling forecast fold purges six sessions; fitted
preprocessing uses only its training rows. The pooled variant fits shared anonymous
features across assets with the same calendar cutoff for every asset. Empirical
5th–95th percentile out-of-fold residuals form uncertainty intervals. They have no
guaranteed future coverage. Feature contribution displays describe only the linear
component, not the complete ensemble.

Risk uses up to 252 aligned daily returns and Ledoit–Wolf covariance. The engine
samples synchronous five-session blocks, de-means historical returns and centers
scenarios on forecast means. These are conditional empirical scenarios, not a
complete market generator or a news model. The default uses 4,096 draws.

Allocation solves a convex objective: negative expected five-session return plus
five-session covariance risk, 0.15 times 95% CVaR, and one-way turnover costs.
CVaR uses an explicit threshold/hinge formulation; annual volatility is a second-order
cone constraint. CLARABEL solves the program. Long-only weights, total weight at
most one, a per-name cap and the ex-ante volatility constraint are checked after
solving. A failed or infeasible solve returns cash with a visible failure status.
The forecast volatility cap cannot guarantee future realized volatility.

Historical evidence uses a cash/share ledger, five-session rebalancing, next-close
fills, drifting shares and terminal liquidation costs. The equal-weight buy-and-hold
benchmark uses the same entry and exit dates. Cash has zero return. Borrowing,
shorting, dividends as separate cash flows, spread dynamics, partial fills, market
impact and taxes are not modeled. Adjusted prices incorporate corporate actions.

## Configuration selection and evidence

The bounded comparison contains four configurations: individual/pooled models,
each with public/private features. Selection uses the mean Sharpe over **two
noncontiguous 126-session windows**, ending 2023-12-29 and 2024-12-31. It is not
the performance of one continuous two-year portfolio. The private factor bank was
selected before these windows. See `experiments/quant_validation_grid.json`.

The public default selected individual fitting (mean validation Sharpe -0.5462,
versus -1.1666 for pooled). The private default selected pooled fitting (0.4426,
versus 0.3785 for individual). Positive validation evidence is limited to this
specific private bank; the service verifies its hash before applying that profile.
The public baseline's negative validation result is retained rather than hidden.

The selected configurations were then evaluated on 2025-11-24 through 2026-05-27,
without changing selection. Public: net return 14.99%, Sharpe 3.02, maximum drawdown
3.06%. Private: net return 13.60%, Sharpe 3.48, maximum drawdown 2.44%. These are
historical simulations on a fixed six-stock universe, not live portfolio results.

The more recent 2026-06-08 through 2026-12-04 window is materially weaker: the selected
private configuration returned **-11.33%**, Sharpe **-1.40**, with **16.72%** maximum
drawdown, versus **-6.47%** for the equal-weight benchmark. This window was inspected
during development and is not an independently untouched test. No claim of
consistent outperformance, optimality or production investment readiness is made.
Both favorable and unfavorable periods remain in the experiment registry.

Early SLSQP debugging runs are superseded. They had failed solves and sensitivity
to asset ordering; their returns must not be used as final performance evidence.
The replacement uses a convex formulation and canonical symbol ordering. All final
validation and current-window runs above have zero optimizer failures.

## Qwen3.5-9B training protocol

The base stays frozen in BF16; rank-16 LoRA updates selected full and linear
attention projections. This engineering policy is a **one-step contextual-bandit
variant of on-policy hindsight distillation**. It is not a full multi-agent
trajectory training run or a full-parameter 9B fine-tune.

The private daily panel contains 25 fixed US stocks. Training episodes mature
before 2023 (4,900 episodes); validation spans 2023–2024 (2,075); final test spans
2025–2026-05 (1,425). Episodes are spaced by six sessions, start in cash and hold
five sessions after next-close entry. Assets are a fixed survivor universe, not
point-in-time index membership. Anonymous inputs omit ticker and date; this does
not prove that the base model's pretraining contains no overlapping market data.

Actions A/B/C correspond to 0/0.5/1 exposure. After the actual assistant prefix,
each action is checked to be one distinct token. For every fresh microbatch, the
current policy samples an action; the frozen same-weight teacher reviews its
matured outcome. An analytic risk-adjusted outcome critic tempers the teacher's
distribution. All targets are captured before the optimizer update. The loss uses
Jensen–Shannon distillation and a reference KL term; a post-update action-KL check
rolls back excessive drift. Only LoRA parameters receive gradients.

The initial run has 64 optimizer steps, batch four, learning rate 2e-5 and seed 42.
Checkpoints at steps 16/32/48/64 are selected by mean risk-adjusted net utility on
a fixed 100-episode validation subset. Step 48 wins among those candidates, but
its utility 0.0011147 is below the unadapted base's 0.0012314. Full serial evaluation subsequently used all 2,075 validation and 1,425 test
episodes with deployment-matched batch-one inference. Validation utility improved
from -0.00405136 to -0.00321179; test utility from -0.00618545 to -0.00503056.
The test mean net episode return was -0.00005796 for the adapter versus -0.00003695
for the base. These are expected episode quantities, not portfolio returns.

Date-block bootstrap intervals for adapter-minus-base utility exclude zero, but
cash (zero utility) and static half exposure still beat the adapter on both splits.
The validation deployment gate therefore remains false. A portfolio weight change
is not authorized by these results. The complete accepted summary is
`experiments/policy_evaluation.json`; all 100 selected-validation predictions reload
with exact equality, weights are finite, and all 72 LoRA-B tensors are nonzero.
An earlier padded-batch evaluation was rejected for inference-contract mismatch;
its metrics are not accepted evidence. Individual episode predictions stay private.

The six-file adapter release is published at
https://huggingface.co/rwlinno/finopd-qwen3.5-9b-policy (commit
`44732b3bca37a026823dd8d07115c6e9b950e798`). Remote LFS SHA-256 matches the evaluated
weights: `4efe593db787ecb1d52519b3289b0e6716c6ca2619fd165ef3064fd1b2b67b4f`.
This is an adapter-only release, not merged full-model weights.

The constrained policy server returns actual action probabilities and adapter SHA.
It is an advisory panel and does not alter optimized weights. A language-policy
validation gain alone would not establish a gain from portfolio-level integration.

## Runtime and release boundaries

The hosted calculation agent currently runs on the Mac; Qwen training/inference use an isolated Isaac
directory and an existing Qwen3.5-9B base. Shared research checkouts and unrelated
GPU jobs are not modified. The remote package versions are torch 2.10, transformers
5.5 and PEFT 0.18.1. CPU and model dependencies are kept separate.

The hosted UI is an owner-only Sites Worker backed by a D1 job queue. The server
agent initiates authenticated outbound HTTPS, synchronizes real snapshots and
claims calculation jobs; no development tunnel is used. Browser credentials remain
separate from backend tokens. Queue tests cover authentication, concurrency, claims,
completion and offline gating. A real hosted parameter change from USD 200,000 /
8% volatility to USD 100,000 / 12% volatility completed and changed the allocation.
The browser input-step issue found during acceptance was fixed. The daily worker
uses completed US sessions; delivery is currently in-app only. Host reboot startup
and market-feed availability remain deployment responsibilities.

The CPU application also passed all 37 tests in Isaac's separate environment and
replayed the same cached market panel with actual Qwen scoring. Its maximum target
weight difference from the Mac was 2.27e-11 and net-return difference 1.75e-13.
Fresh Yahoo retrieval from Isaac returned a rate-limit error, and authenticated
requests from that host to the published Site returned HTTP 403. Independent
server-only daily operation is therefore **not verified**. The hosted agent and
fresh market retrieval remain on the Mac, while Qwen inference stays on Isaac.
The temporary remote CPU acceptance services are stopped after verification;
no duplicate remote daily worker is left retrying an unavailable data route.
See `experiments/runtime_acceptance.json` and the tested CPU dependency lock.

Regression checks cover label delay, future-data invariance, shared-model causality,
asset-order invariance, solver feasibility, private-source redaction, fee timing,
calendar handling, API authentication, model failure and memory maturity. Browser
checks cover bilingual navigation, refresh persistence, real API results and layout.

Manuscript sources were not edited during this engineering iteration. Historical
research source remains on its original branch. The public release contains basic
features and the private-provider interface, not private formulas or market snapshots.

Implementation references: [CVXPY solvers](https://www.cvxpy.org/tutorial/solvers/),
[Qwen3.5 Transformers support](https://huggingface.co/docs/transformers/model_doc/qwen3_5),
[D1 documentation](https://developers.cloudflare.com/d1/).
