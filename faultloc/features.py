"""
features.py
Feature engineering (Section 4.5) and the three feature configurations
used to handle the unknown fault resistance (Section 4.5.4).
"""

import numpy as np
import pandas as pd
from sklearn.model_selection import KFold
from sklearn.preprocessing import MinMaxScaler
from sklearn.svm import SVR

from . import config as cfg


def add_derived_features(df):
    """Adds the seven derived features to a frame of raw ETAP quantities.

    The same function is applied to clean and to noise-corrupted data, so the
    derived features are always recomputed from the quantities a measuring
    device would actually record.
    """
    d = df.copy()
    i1 = d["I1_kA"].abs() + cfg.EPS
    d["I0_I1"] = d["I0_kA"].abs() / i1
    d["I2_I1"] = d["I2_kA"].abs() / i1
    d["I_total"] = np.sqrt(d["Ia_kA"] ** 2 + d["Ib_kA"] ** 2 + d["Ic_kA"] ** 2)
    d["V_dep"] = 100.0 - d["Va_pct"]
    d["V_avg"] = (d["Va_pct"] + d["Vb_pct"] + d["Vc_pct"]) / 3.0
    angle = np.deg2rad(np.where(d["fault_type"] == "LGF", d["Ia_ang"], d["Ib_ang"]))
    d["cos_If"] = np.cos(angle)
    d["sin_If"] = np.sin(angle)
    return d


def load_dataset(path):
    """Reads dataset.csv produced by extract.py and adds the derived features."""
    df = pd.read_csv(path)
    required = ["distance_km", "resistance_ohm", "fault_type"] + cfg.RAW_ANGLES + cfg.RAW_MAGNITUDES
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise SystemExit(f"{path} is missing columns {missing}. Create it with: python -m faultloc.extract")
    df = df[df.fault_type.isin(cfg.FAULT_TYPES)]
    return add_derived_features(df.dropna(subset=required).reset_index(drop=True))


def _resistance_estimator():
    return SVR(kernel="rbf", C=100.0, epsilon=0.5, gamma="scale")


def build_matrices(train, test, config):
    """Returns scaled (X_train, X_test, feature_names) for one configuration.

    A  : all 16 features (fault-bus voltages included) + true fault resistance
    B  : 11 current-based features measurable at the substation (deployable)
    C  : the 11 features of B + fault resistance estimated by an SVR
    RF0: current magnitudes only (first-iteration baseline)

    The scaler is fitted on the training rows only, so no information from
    the test rows reaches the model.
    """
    if config == "RF0":
        names = list(cfg.CURRENT_ONLY_FEATURES)
        Xtr, Xte = train[names].values, test[names].values
    else:
        names = list(cfg.ALL_FEATURES if config == "A" else cfg.MEASURABLE_FEATURES)
        Xtr, Xte = train[names].values, test[names].values
        if config == "A":
            Xtr = np.column_stack([Xtr, train["resistance_ohm"].values])
            Xte = np.column_stack([Xte, test["resistance_ohm"].values])
            names.append("Rf")
        elif config == "C":
            rf_true = train["resistance_ohm"].values
            # Out-of-fold estimates for the training rows, so that the distance
            # model learns from resistance estimates with realistic errors.
            rf_train = np.zeros(len(Xtr))
            for tr, va in KFold(3, shuffle=True, random_state=cfg.SEED).split(Xtr):
                sc = MinMaxScaler().fit(Xtr[tr])
                rf_train[va] = _resistance_estimator().fit(sc.transform(Xtr[tr]), rf_true[tr]).predict(sc.transform(Xtr[va]))
            sc = MinMaxScaler().fit(Xtr)
            rf_test = _resistance_estimator().fit(sc.transform(Xtr), rf_true).predict(sc.transform(Xte))
            Xtr = np.column_stack([Xtr, rf_train])
            Xte = np.column_stack([Xte, rf_test])
            names.append("Rf_est")
        elif config != "B":
            raise ValueError(f"unknown configuration {config}")
    # Features that are constant for this fault type (for example I0 in LLF and
    # LLL faults, or the healthy-phase currents in LGF faults) carry no
    # information. They are removed, because min-max scaling of an almost
    # constant column would turn small measurement errors into large inputs.
    keep = informative_columns(Xtr)
    Xtr, Xte = Xtr[:, keep], Xte[:, keep]
    names = [n for n, k in zip(names, keep) if k]
    scaler = MinMaxScaler().fit(Xtr)
    # Test values outside the training range are allowed, within limits.
    return scaler.transform(Xtr), np.clip(scaler.transform(Xte), -0.5, 1.5), names


def informative_columns(X, rel_tol=1e-3, abs_tol=1e-9):
    """Boolean mask of columns whose spread is not negligible."""
    spread = X.max(axis=0) - X.min(axis=0)
    level = np.abs(X).mean(axis=0)
    return spread > (abs_tol + rel_tol * level)


def resistance_estimation_error(train, test):
    """RMSE (ohm) of the stage-one resistance estimator of Configuration C."""
    Xtr, Xte = train[cfg.MEASURABLE_FEATURES].values, test[cfg.MEASURABLE_FEATURES].values
    sc = MinMaxScaler().fit(Xtr)
    pred = _resistance_estimator().fit(sc.transform(Xtr), train["resistance_ohm"].values).predict(sc.transform(Xte))
    return float(np.sqrt(np.mean((pred - test["resistance_ohm"].values) ** 2)))
