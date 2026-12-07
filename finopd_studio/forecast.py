"""Small transparent forecast; empirical residual range, not a price guarantee.

The final 60 labelled samples are reserved for calibration. Labels crossing that
boundary are purged. No target extending beyond the requested cutoff is used.
"""
import numpy as np
import pandas as pd

def forecast(frame: pd.DataFrame, horizon=5):
    close = frame.close.astype(float)
    ret = np.log(close).diff()
    features = pd.DataFrame({"r5": np.log(close / close.shift(5)),
                             "r20": np.log(close / close.shift(20)),
                             "trend": close / close.rolling(50).mean() - 1,
                             "vol": ret.rolling(20).std()})
    target = np.log(close.shift(-horizon) / close)
    valid = features.notna().all(axis=1) & target.notna()
    x, y = features.loc[valid].to_numpy(), target.loc[valid].to_numpy()
    if len(y) < 100:
        return {"available": False, "reason": "At least 155 bars required", "horizon_sessions": horizon}
    split = len(y) - 60
    train = x[:split-horizon]
    mean, std = train.mean(0), train.std(0) + 1e-8
    def design(a): return np.column_stack([np.ones(len(a)), (a - mean) / std])
    a = design(train)
    penalty = np.diag([0., 10., 10., 10., 10.])
    beta = np.linalg.solve(a.T @ a + penalty, a.T @ y[:split-horizon])
    residuals = y[split:] - design(x[split:]) @ beta
    pred = float(design(features.iloc[[-1]].to_numpy())[0] @ beta)
    lo, hi = pred + np.quantile(residuals, [.1, .9])
    last = float(close.iloc[-1])
    return {"available": True, "method": "ridge-purged-residual-v1", "horizon_sessions": horizon,
            "expected_return": float(np.expm1(pred)), "price_mid": float(last*np.exp(pred)),
            "price_low": float(last*np.exp(lo)), "price_high": float(last*np.exp(hi)),
            "range_label": "Empirical 10–90% residual range; coverage not guaranteed",
            "training_samples": len(train), "calibration_samples": 60,
            "last_observation": str(frame.index[-1].date()),
            "trained_policy": False}
