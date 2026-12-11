"""
models.py
The five distance regressors and the fault type classifier (Section 4.6).
"""

import numpy as np
from scipy.optimize import differential_evolution
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_squared_error
from sklearn.model_selection import KFold
from sklearn.neural_network import MLPRegressor
from sklearn.svm import SVC, SVR

from . import config as cfg


class TakagiSugenoFIS:
    """Takagi-Sugeno fuzzy inference system (Section 4.6.5).

    Inputs: zero-sequence current I0 and total current I_total, each with three
    triangular membership functions (Low, Medium, High), giving nine rules with
    linear consequents d = p0 + p1*I0 + p2*I_total. The consequents are fitted
    by weighted least squares with a small ridge penalty. Outputs are limited to
    the training distance range, and events whose total firing strength is below
    a threshold are returned as NaN ("not applicable").
    """

    def __init__(self, ridge=1e-3, min_firing=1e-6):
        self.ridge = ridge
        self.min_firing = min_firing

    @staticmethod
    def _memberships(x, lo, hi):
        if hi - lo < 1e-9:  # input absent, e.g. I0 = 0 for LLF and LLL faults
            return np.column_stack([np.ones_like(x), np.zeros_like(x), np.zeros_like(x)])
        mid = 0.5 * (lo + hi)
        low = np.clip((mid - x) / (mid - lo), 0.0, 1.0)
        med = np.clip(1.0 - np.abs(x - mid) / (mid - lo), 0.0, 1.0)
        high = np.clip((x - mid) / (hi - mid), 0.0, 1.0)
        return np.column_stack([low, med, high])

    def _firing(self, i0, it):
        a = self._memberships(i0, *self.range_i0)
        b = self._memberships(it, *self.range_it)
        return np.einsum("ni,nj->nij", a, b).reshape(len(i0), 9)

    def _inputs(self, X):
        # I0 is removed from the feature set when it is constant (LLF, LLL);
        # the rule base then sees I0 = 0 and reduces to a single input.
        i0 = X[:, self.i0] if self.i0 is not None else np.zeros(len(X))
        return i0, X[:, self.it]

    def fit(self, X, y, feature_names):
        self.i0 = feature_names.index("I0_kA") if "I0_kA" in feature_names else None
        self.it = feature_names.index("I_total")
        i0, it = self._inputs(X)
        self.range_i0 = (i0.min(), i0.max())
        self.range_it = (it.min(), it.max())
        self.y_range = (y.min(), y.max())
        W = self._firing(i0, it)
        Z = np.column_stack([np.ones_like(i0), i0, it])
        self.P = np.zeros((9, 3))
        for k in range(9):
            w = W[:, k]
            if w.sum() < 1e-9:
                self.P[k] = [y.mean(), 0.0, 0.0]
                continue
            A = Z.T @ (Z * w[:, None]) + self.ridge * np.eye(3)
            self.P[k] = np.linalg.solve(A, Z.T @ (w * y))
        return self

    def predict(self, X):
        i0, it = self._inputs(X)
        W = self._firing(i0, it)
        consequents = np.column_stack([np.ones_like(i0), i0, it]) @ self.P.T
        total = W.sum(axis=1)
        out = np.where(total > self.min_firing,
                       (W * consequents).sum(axis=1) / np.maximum(total, 1e-12), np.nan)
        return np.clip(out, *self.y_range)


def tune_svr_de(X, y, maxiter=cfg.DE_MAXITER, seed=cfg.SEED):
    """Differential Evolution search for SVR hyperparameters (Section 4.6.6).

    Search space: log10(C), log10(epsilon), log10(gamma) within DE_BOUNDS_LOG10.
    Objective: RMSE of an inner k-fold cross-validation on (X, y) only, where
    (X, y) is always the training portion of an outer fold.
    """
    bounds = [cfg.DE_BOUNDS_LOG10[k] for k in ("C", "epsilon", "gamma")]
    splits = list(KFold(cfg.DE_INNER_FOLDS, shuffle=True, random_state=seed).split(X))

    def objective(v):
        C, eps, gamma = 10.0 ** v
        errors = []
        for tr, va in splits:
            m = SVR(kernel="rbf", C=C, epsilon=eps, gamma=gamma).fit(X[tr], y[tr])
            errors.append(mean_squared_error(y[va], m.predict(X[va])))
        return float(np.sqrt(np.mean(errors)))

    res = differential_evolution(objective, bounds, popsize=cfg.DE_POPSIZE, maxiter=maxiter,
                                 tol=cfg.DE_TOL, seed=seed, polish=False)
    C, eps, gamma = 10.0 ** res.x
    return {"C": float(C), "epsilon": float(eps), "gamma": float(gamma)}


def fit_regressor(name, X, y, feature_names, quick=False):
    """Fits one distance model. Returns (model, selected_hyperparameters or None)."""
    if name == "RF":
        return RandomForestRegressor(n_estimators=100 if quick else cfg.RF_TREES,
                                     random_state=cfg.SEED).fit(X, y), None
    if name == "ANN":
        return MLPRegressor(hidden_layer_sizes=cfg.ANN_LAYERS, activation="relu", solver="adam",
                            learning_rate_init=1e-3, early_stopping=True, validation_fraction=0.15,
                            n_iter_no_change=10, max_iter=2000, random_state=cfg.SEED).fit(X, y), None
    if name == "SVR":
        return SVR(kernel="rbf", **cfg.SVR_FIXED).fit(X, y), None
    if name == "TS-FIS":
        return TakagiSugenoFIS().fit(X, y, feature_names), None
    if name == "DE-SVR":
        params = tune_svr_de(X, y, maxiter=5 if quick else cfg.DE_MAXITER)
        return SVR(kernel="rbf", **params).fit(X, y), params
    raise ValueError(name)


def fault_classifier():
    """SVM classifier that routes each event to its fault-type model (Section 4.6.7)."""
    return SVC(kernel="rbf", **cfg.CLASSIFIER)
