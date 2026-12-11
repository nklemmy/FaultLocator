"""
evaluation.py
Validation framework (Section 4.7): repeated stratified cross-validation with
nested DE tuning, leave-one-distance-out validation, paired statistical
comparison, measurement noise robustness, fault type classification and the
complete classify-then-locate pipeline.
"""

import numpy as np
import pandas as pd
from scipy.stats import wilcoxon
from sklearn.metrics import (accuracy_score, confusion_matrix, f1_score,
                             mean_absolute_error, mean_squared_error, r2_score)
from sklearn.model_selection import RepeatedStratifiedKFold, StratifiedKFold
from sklearn.preprocessing import MinMaxScaler

from . import config as cfg
from .features import build_matrices, resistance_estimation_error
from .models import fault_classifier, fit_regressor
from .noise import corrupt, noise_levels, reference_rms


# ----------------------------------------------------------------------------
# Metrics (Section 4.7.7)
# ----------------------------------------------------------------------------
def distance_metrics(y_true, y_pred, span_km):
    """RMSE, MAE, MaxErr, NRMSE and R2. NaN predictions (TS-FIS 'not applicable')
    are excluded and reported through the coverage value."""
    ok = ~np.isnan(y_pred)
    if not ok.any():
        return dict(RMSE=np.nan, MAE=np.nan, MaxErr=np.nan, NRMSE=np.nan, R2=np.nan, coverage=0.0)
    yt, yp = y_true[ok], y_pred[ok]
    rmse = float(np.sqrt(mean_squared_error(yt, yp)))
    r2 = float(r2_score(yt, yp)) if len(yt) > 1 and np.var(yt) > 0 else np.nan
    return dict(RMSE=rmse, MAE=float(mean_absolute_error(yt, yp)), MaxErr=float(np.max(np.abs(yt - yp))),
                NRMSE=100.0 * rmse / span_km, R2=r2, coverage=float(ok.mean()))


def _distance_strata(df):
    return pd.factorize(df["distance_km"].round(3))[0]


def _split_by_fault(data):
    for ft in cfg.FAULT_TYPES:
        sub = data[data.fault_type == ft].reset_index(drop=True)
        if len(sub):
            yield ft, sub


# ----------------------------------------------------------------------------
# Repeated stratified CV with nested DE (Sections 4.7.2 and 4.7.3)
# ----------------------------------------------------------------------------
def _cv_fold(ft, df, fold, tr, te, configs, quick):
    rows, hyper, rf_err = [], [], []
    y = df["distance_km"].values
    span = y.max() - y.min()
    train, test = df.iloc[tr], df.iloc[te]
    for config in configs:
        Xtr, Xte, names = build_matrices(train, test, config)
        for algo in cfg.ALGORITHMS:
            model, params = fit_regressor(algo, Xtr, y[tr], names, quick)
            rows.append(dict(fault=ft, config=config, algo=algo, fold=fold,
                             **distance_metrics(y[te], model.predict(Xte), span)))
            if params:
                hyper.append(dict(fault=ft, config=config, fold=fold, **params))
    # First-iteration baseline: Random Forest on current magnitudes only
    Xtr, Xte, names = build_matrices(train, test, "RF0")
    model, _ = fit_regressor("RF", Xtr, y[tr], names, quick)
    rows.append(dict(fault=ft, config="RF0", algo="RF (currents only)", fold=fold,
                     **distance_metrics(y[te], model.predict(Xte), span)))
    if "C" in configs:
        rf_err.append(dict(fault=ft, fold=fold, Rf_RMSE_ohm=resistance_estimation_error(train, test)))
    return rows, hyper, rf_err


def repeated_cv(data, configs, quick=False, progress=print, n_jobs=2):
    from joblib import Parallel, delayed
    repeats = 2 if quick else cfg.CV_REPEATS
    tasks = []
    for ft, df in _split_by_fault(data):
        rskf = RepeatedStratifiedKFold(n_splits=cfg.CV_FOLDS, n_repeats=repeats, random_state=cfg.SEED)
        tasks += [(ft, df, fold, tr, te) for fold, (tr, te) in enumerate(rskf.split(df, _distance_strata(df)))]
    rows, hyper, rf_err = [], [], []
    for k, (r, h, e) in enumerate(Parallel(n_jobs=n_jobs, return_as="generator")(
            delayed(_cv_fold)(ft, df, fold, tr, te, configs, quick) for ft, df, fold, tr, te in tasks)):
        rows += r; hyper += h; rf_err += e
        progress(f"  cross-validation: task {k + 1} of {len(tasks)}")
    return pd.DataFrame(rows), pd.DataFrame(hyper), pd.DataFrame(rf_err)


def summarise_cv(folds):
    s = folds.groupby(["config", "fault", "algo"]).agg(
        RMSE_mean=("RMSE", "mean"), RMSE_sd=("RMSE", "std"),
        MAE_mean=("MAE", "mean"), MAE_sd=("MAE", "std"),
        MaxErr_mean=("MaxErr", "mean"), NRMSE_mean=("NRMSE", "mean"),
        R2_mean=("R2", "mean"), R2_sd=("R2", "std"), coverage=("coverage", "mean")).reset_index()
    order = cfg.ALGORITHMS + ["RF (currents only)"]
    s["algo"] = pd.Categorical(s["algo"], order)
    s["fault"] = pd.Categorical(s["fault"], cfg.FAULT_TYPES)
    return s.sort_values(["config", "fault", "algo"]).reset_index(drop=True)


def summarise_hyperparameters(hyper):
    if hyper.empty:
        return hyper
    return hyper.groupby(["config", "fault"]).agg(
        C_median=("C", "median"), C_min=("C", "min"), C_max=("C", "max"),
        epsilon_median=("epsilon", "median"), epsilon_min=("epsilon", "min"), epsilon_max=("epsilon", "max"),
        gamma_median=("gamma", "median"), gamma_min=("gamma", "min"), gamma_max=("gamma", "max")).reset_index()


# ----------------------------------------------------------------------------
# Paired comparison DE-SVR vs fixed SVR (Section 4.7.5)
# ----------------------------------------------------------------------------
def wilcoxon_de_vs_svr(folds):
    rows = []
    for config in sorted(set(folds.config) - {"RF0"}):
        for ft in cfg.FAULT_TYPES:
            pick = lambda a: folds[(folds.config == config) & (folds.fault == ft) & (folds.algo == a)].sort_values("fold")["RMSE"].values
            de, svr = pick("DE-SVR"), pick("SVR")
            if len(de) == 0:
                continue
            try:
                stat, p = wilcoxon(de, svr)
            except ValueError:  # identical results in every fold
                stat, p = np.nan, 1.0
            rows.append(dict(config=config, fault=ft, DE_SVR_RMSE=de.mean(), SVR_RMSE=svr.mean(),
                             folds_DE_better=int((de < svr).sum()), folds=len(de), W=stat, p_value=p,
                             significant=bool(p < cfg.WILCOXON_ALPHA)))
    return pd.DataFrame(rows)


# ----------------------------------------------------------------------------
# Leave-one-distance-out (Section 4.7.4)
# ----------------------------------------------------------------------------
def _lodo_task(ft, df, config, algo, quick):
    y = df["distance_km"].values
    span = y.max() - y.min()
    distances = np.sort(df["distance_km"].unique())
    edges = {distances[0], distances[-1]}
    per_distance, yt_all, yp_all = [], [], []
    for d in distances:
        te = np.isclose(y, d)
        Xtr, Xte, names = build_matrices(df[~te], df[te], config)
        model, _ = fit_regressor(algo, Xtr, y[~te], names, quick)
        pred = model.predict(Xte)
        m = distance_metrics(y[te], pred, span)
        m.pop("R2")  # undefined: one true distance per fold
        per_distance.append(dict(fault=ft, config=config, algo=algo, held_out_km=d,
                                 role="extrapolation" if d in edges else "interpolation", **m))
        yt_all.append(y[te]); yp_all.append(pred)
    yt, yp = np.concatenate(yt_all), np.concatenate(yp_all)
    ok = ~np.isnan(yp)
    inner = ok & ~np.isin(yt, list(edges))
    pooled = dict(
        fault=ft, config=config, algo=algo,
        RMSE_all=float(np.sqrt(mean_squared_error(yt[ok], yp[ok]))) if ok.any() else np.nan,
        R2_all=float(r2_score(yt[ok], yp[ok])) if ok.sum() > 1 else np.nan,
        RMSE_interpolation=float(np.sqrt(mean_squared_error(yt[inner], yp[inner]))) if inner.any() else np.nan,
        R2_interpolation=float(r2_score(yt[inner], yp[inner])) if inner.sum() > 1 else np.nan)
    return per_distance, pooled


def leave_one_distance_out(data, configs, quick=False, progress=print, n_jobs=2):
    from joblib import Parallel, delayed
    tasks = [(ft, df, c, a) for ft, df in _split_by_fault(data) for c in configs for a in cfg.ALGORITHMS]
    per_distance, pooled = [], []
    for k, (pdist, pool) in enumerate(Parallel(n_jobs=n_jobs, return_as="generator")(
            delayed(_lodo_task)(ft, df, c, a, quick) for ft, df, c, a in tasks)):
        per_distance += pdist; pooled.append(pool)
        progress(f"  leave-one-distance-out: task {k + 1} of {len(tasks)}")
    return pd.DataFrame(per_distance), pd.DataFrame(pooled)


# ----------------------------------------------------------------------------
# Noise robustness (Section 4.7.6), Configuration B
# ----------------------------------------------------------------------------
def noise_robustness(data, augment, quick=False, progress=print):
    rng = np.random.default_rng(cfg.SEED)
    rms = reference_rms(data)
    repeats = 10 if quick else cfg.NOISE_REPEATS
    aug_level = ("transformer", cfg.AUGMENT_LEVEL[0], cfg.AUGMENT_LEVEL[1], "aug")
    levels = [("clean", None, None, "Clean")] + noise_levels()
    rows = []
    for ft, df in _split_by_fault(data):
        y = df["distance_km"].values
        span = y.max() - y.min()
        skf = StratifiedKFold(cfg.CV_FOLDS, shuffle=True, random_state=cfg.SEED)
        for fold, (tr, te) in enumerate(skf.split(df, _distance_strata(df))):
            train, test = df.iloc[tr], df.iloc[te]
            if augment:  # noisy copies are added to the training fold only
                train = pd.concat([train] + [corrupt(train, aug_level, rng, rms) for _ in range(cfg.AUGMENT_COPIES)],
                                  ignore_index=True)
            ytr = train["distance_km"].values
            Xtr, _, names = build_matrices(train, test, "B")
            models = {a: fit_regressor(a, Xtr, ytr, names, quick)[0] for a in cfg.ALGORITHMS}
            for level in levels:
                n = 1 if level[0] == "clean" else repeats
                scores = {a: [] for a in cfg.ALGORITHMS}
                for _ in range(n):
                    noisy = test if level[0] == "clean" else corrupt(test, level, rng, rms)
                    _, Xte, _ = build_matrices(train, noisy, "B")
                    for a, m in models.items():
                        scores[a].append(distance_metrics(y[te], m.predict(Xte), span)["RMSE"])
                for a in cfg.ALGORITHMS:
                    rows.append(dict(training="noise-augmented" if augment else "clean", fault=ft, algo=a,
                                     level=level[3], fold=fold, RMSE=float(np.nanmean(scores[a]))))
        progress(f"  noise robustness ({'augmented' if augment else 'clean'} training) {ft}")
    return pd.DataFrame(rows)


def summarise_noise(noise_rows):
    order = ["Clean"] + [lv[3] for lv in noise_levels()]
    t = noise_rows.groupby(["training", "fault", "algo", "level"])["RMSE"].mean().unstack("level")
    return t[[c for c in order if c in t.columns]].reset_index()


# ----------------------------------------------------------------------------
# Fault type classifier (Section 4.6.7)
# ----------------------------------------------------------------------------
def classifier_evaluation(data, quick=False):
    rng = np.random.default_rng(cfg.SEED)
    rms = reference_rms(data)
    y = data["fault_type"].values
    rskf = RepeatedStratifiedKFold(n_splits=cfg.CV_FOLDS, n_repeats=2 if quick else cfg.CV_REPEATS,
                                   random_state=cfg.SEED)
    k = len(cfg.FAULT_TYPES); rows, cm = [], np.zeros((k, k), dtype=int)
    for fold, (tr, te) in enumerate(rskf.split(data, y)):
        scaler = MinMaxScaler().fit(data.iloc[tr][cfg.MEASURABLE_FEATURES].values)
        clf = fault_classifier().fit(scaler.transform(data.iloc[tr][cfg.MEASURABLE_FEATURES].values), y[tr])
        for level in [("clean", None, None, "Clean")] + noise_levels():
            test = data.iloc[te] if level[0] == "clean" else corrupt(data.iloc[te], level, rng, rms)
            pred = clf.predict(np.clip(scaler.transform(test[cfg.MEASURABLE_FEATURES].values), -0.5, 1.5))
            rows.append(dict(level=level[3], fold=fold, accuracy=accuracy_score(y[te], pred),
                             macro_F1=f1_score(y[te], pred, average="macro")))
            if level[0] == "clean":
                cm += confusion_matrix(y[te], pred, labels=cfg.FAULT_TYPES)
    order = ["Clean"] + [lv[3] for lv in noise_levels()]
    summary = (pd.DataFrame(rows).groupby("level")
               .agg(accuracy_mean=("accuracy", "mean"), accuracy_sd=("accuracy", "std"), macro_F1_mean=("macro_F1", "mean"))
               .reindex(order).reset_index())
    cm = pd.DataFrame(cm, index=[f"True {f}" for f in cfg.FAULT_TYPES], columns=[f"Predicted {f}" for f in cfg.FAULT_TYPES])
    return summary, cm


# ----------------------------------------------------------------------------
# Complete pipeline: classify, then locate with DE-SVR (Section 4.6.1)
# ----------------------------------------------------------------------------
def pipeline_evaluation(data, quick=False, progress=print):
    """Five-fold evaluation of the full chain on Configuration B: the classifier
    selects the fault-type model, so misclassification errors are included."""
    y_type = data["fault_type"].values
    y_dist = data["distance_km"].values
    span = y_dist.max() - y_dist.min()
    strata = pd.Series(y_type).str.cat(pd.Series(_distance_strata(data)).astype(str), sep="_")
    skf = StratifiedKFold(cfg.CV_FOLDS, shuffle=True, random_state=cfg.SEED)
    rows = []
    for fold, (tr, te) in enumerate(skf.split(data, pd.factorize(strata)[0] if strata.value_counts().min() >= cfg.CV_FOLDS else y_type)):
        train, test = data.iloc[tr], data.iloc[te]
        scaler = MinMaxScaler().fit(train[cfg.MEASURABLE_FEATURES].values)
        clf = fault_classifier().fit(scaler.transform(train[cfg.MEASURABLE_FEATURES].values), y_type[tr])
        routed = clf.predict(np.clip(scaler.transform(test[cfg.MEASURABLE_FEATURES].values), -0.5, 1.5))
        pred = np.full(len(test), np.nan)
        for ft in cfg.FAULT_TYPES:
            sub = train[train.fault_type == ft]
            idx = np.where(routed == ft)[0]
            if len(idx) == 0 or len(sub) < 5:
                continue
            Xtr, Xte, names = build_matrices(sub, test.iloc[idx], "B")
            model, _ = fit_regressor("DE-SVR", Xtr, sub["distance_km"].values, names, quick)
            pred[idx] = model.predict(Xte)
        m = distance_metrics(y_dist[te], pred, span)
        rows.append(dict(fold=fold, classification_accuracy=accuracy_score(y_type[te], routed), **m))
        progress(f"  complete pipeline: fold {fold + 1} of {cfg.CV_FOLDS}")
    return pd.DataFrame(rows)


def out_of_fold_predictions(data, config="B", algo="DE-SVR", quick=False):
    """One prediction per record from a single stratified 5-fold split (for plots)."""
    rows = []
    for ft, df in _split_by_fault(data):
        y = df["distance_km"].values
        skf = StratifiedKFold(cfg.CV_FOLDS, shuffle=True, random_state=cfg.SEED)
        for tr, te in skf.split(df, _distance_strata(df)):
            Xtr, Xte, names = build_matrices(df.iloc[tr], df.iloc[te], config)
            model, _ = fit_regressor(algo, Xtr, y[tr], names, quick)
            for t, p in zip(y[te], model.predict(Xte)):
                rows.append(dict(fault=ft, true_km=t, pred_km=p))
    return pd.DataFrame(rows)
