"""Feature names without CPU data-frame dependencies, shared by model serving."""
FEATURES = [f'momentum_{n}' for n in (1,5,10,20,60)] + [f'volatility_{n}' for n in (5,20,60)] + ['downside_vol','range_fraction','body_fraction','volume_z','volume_trend','price_z','sma_gap','rsi','drawdown_60','skew_20','return_autocorr','range_position']
