import numpy as np
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error


def predict(model, windows):
    x = np.atleast_2d(windows)
    method = model["method"]
    if method == "persistence":
        return x[:, -1]
    if method == "moving average":
        return x[:, -6:].mean(axis=1)
    return x[:, -1] + (x - x[:, -1:]) @ model["weights"] + model["intercept"]


def series_diagnostics(series: np.ndarray) -> dict:
    """Compute stationarity and lag-autocorrelation diagnostics via statsmodels."""
    from statsmodels.tsa.stattools import acf, adfuller

    sample = np.asarray(series, dtype=float)[::12]
    stat, pval, *_ = adfuller(sample, maxlag=12, autolag="AIC")
    ac = acf(sample, nlags=3, fft=True)
    return {
        "adf_statistic": float(stat),
        "adf_pvalue": float(pval),
        "stationary_at_5pct": bool(pval < 0.05),
        "lag1_autocorr_1min": float(ac[1]),
    }


def benchmark(splits):
    (x, y), (vx, vy), (tx, ty) = splits
    ridge = Ridge(alpha=1).fit(x - x[:, -1:], y - x[:, -1])
    models = [
        {"method": "persistence"},
        {"method": "moving average"},
        {"method": "ridge", "weights": ridge.coef_.tolist(), "intercept": float(ridge.intercept_)},
    ]
    scores = {}
    scale = np.abs(np.diff(y)).mean()
    for model in models:
        predicted = predict(model, tx)
        scores[model["method"]] = {
            "validation_mae": mean_absolute_error(vy, predict(model, vx)),
            "test_mae": mean_absolute_error(ty, predicted),
            "test_rmse": float(np.sqrt(mean_squared_error(ty, predicted))),
            "test_mase": float(np.mean(abs(ty - predicted)) / scale),
        }
    champion = min(models, key=lambda m: scores[m["method"]]["validation_mae"])
    champion["interval90"] = float(np.quantile(abs(vy - predict(champion, vx)), .9))
    return champion, scores
