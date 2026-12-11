"""
reporting.py
Writes the results: an Excel workbook with every table, a Word file with the
main tables formatted for Chapter 5, and black-and-white figures.
"""

import os

import numpy as np
import pandas as pd

from . import config as cfg
from .noise import noise_levels


def write_excel(path, sheets):
    with pd.ExcelWriter(path) as xw:
        for name, frame in sheets.items():
            if frame is not None and len(frame):
                frame.to_excel(xw, sheet_name=name[:31], index=not isinstance(frame.index, pd.RangeIndex))


# ----------------------------------------------------------------------------
# Figures
# ----------------------------------------------------------------------------
def _plt():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.family": "serif", "font.size": 9, "axes.spines.top": False, "axes.spines.right": False})
    return plt


GREYS = ["0.10", "0.35", "0.55", "0.75", "0.95"]
HATCH = ["", "//", "..", "xx", "\\\\"]
MARK = ["o", "s", "^", "v", "D"]
LINE = ["-", "--", ":", "-.", (0, (5, 1))]


def fig_correlation(data, path):
    plt = _plt()
    cols = ["distance_km", "resistance_ohm"] + cfg.MEASURABLE_FEATURES
    corr = data[cols].corr().values
    fig, ax = plt.subplots(figsize=(7, 6))
    im = ax.imshow(corr, cmap="Greys", vmin=-1, vmax=1)
    ax.set_xticks(range(len(cols))); ax.set_yticks(range(len(cols)))
    ax.set_xticklabels(cols, rotation=90, fontsize=7); ax.set_yticklabels(cols, fontsize=7)
    for i in range(len(cols)):
        for j in range(len(cols)):
            ax.text(j, i, f"{corr[i, j]:.1f}", ha="center", va="center", fontsize=5,
                    color="white" if abs(corr[i, j]) > 0.6 else "black")
    fig.colorbar(im, ax=ax, fraction=0.046)
    fig.tight_layout(); fig.savefig(path, dpi=300); plt.close(fig)


def fig_cv_rmse(summary, config, path):
    plt = _plt()
    s = summary[(summary.config == config) & summary.algo.isin(cfg.ALGORITHMS)]
    fig, ax = plt.subplots(figsize=(6.5, 3.2))
    w = 0.16
    for k, a in enumerate(cfg.ALGORITHMS):
        r = s[s.algo == a].set_index("fault").reindex(cfg.FAULT_TYPES)
        ax.bar(np.arange(len(cfg.FAULT_TYPES)) + (k - 2) * w, r["RMSE_mean"], w, yerr=r["RMSE_sd"], capsize=2,
               color=GREYS[k], edgecolor="black", hatch=HATCH[k], label=a, linewidth=0.6)
    ax.set_xticks(range(len(cfg.FAULT_TYPES))); ax.set_xticklabels(cfg.FAULT_TYPES)
    ax.set_ylabel("RMSE (km), mean ± SD"); ax.set_yscale("log")
    ax.legend(ncol=5, fontsize=7, frameon=False, loc="upper center", bbox_to_anchor=(0.5, 1.16))
    fig.tight_layout(); fig.savefig(path, dpi=300); plt.close(fig)


def fig_lodo(per_distance, config, path):
    plt = _plt()
    fig, ax = plt.subplots(figsize=(6.5, 3))
    for k, ft in enumerate(cfg.FAULT_TYPES):
        s = per_distance[(per_distance.fault == ft) & (per_distance.algo == "DE-SVR") & (per_distance.config == config)]
        ax.plot(s.held_out_km, s.RMSE, marker=MARK[k], color="black", linestyle=LINE[k], linewidth=0.9, label=ft)
    ax.set_xlabel("Held-out fault distance (km)"); ax.set_ylabel("RMSE (km)")
    ax.legend(frameon=False, ncol=4)
    fig.tight_layout(); fig.savefig(path, dpi=300); plt.close(fig)


def fig_noise(noise_summary, training, path):
    plt = _plt()
    order = ["Clean"] + [lv[3] for lv in noise_levels()]
    t = noise_summary[noise_summary.training == training]
    fig, axes = plt.subplots(1, len(cfg.FAULT_TYPES), figsize=(7, 2.9), sharey=True)
    for ax, ft in zip(axes, cfg.FAULT_TYPES):
        for k, a in enumerate(cfg.ALGORITHMS):
            r = t[(t.fault == ft) & (t.algo == a)]
            if r.empty:
                continue
            ax.plot(range(len(order)), [r[c].values[0] if c in r else np.nan for c in order],
                    marker=MARK[k], color="black", linestyle=LINE[k], linewidth=0.8, markersize=3, label=a)
        ax.set_title(ft); ax.set_xticks(range(len(order)))
        ax.set_xticklabels(order, rotation=60, ha="right", fontsize=6); ax.set_yscale("log")
    axes[0].set_ylabel("RMSE (km)"); axes[0].legend(fontsize=6, frameon=False)
    fig.tight_layout(); fig.savefig(path, dpi=300); plt.close(fig)


def fig_true_vs_predicted(folds_pred, path):
    """Out-of-fold predictions of DE-SVR (Configuration B) for every fault type."""
    plt = _plt()
    fig, axes = plt.subplots(1, len(cfg.FAULT_TYPES), figsize=(7, 2.5))
    for ax, ft in zip(axes, cfg.FAULT_TYPES):
        s = folds_pred[folds_pred.fault == ft]
        ax.scatter(s.true_km, s.pred_km, s=8, facecolors="none", edgecolors="black", linewidths=0.6)
        lim = [0, max(s.true_km.max(), s.pred_km.max()) * 1.05]
        ax.plot(lim, lim, color="0.5", linewidth=0.8)
        ax.set_title(ft); ax.set_xlabel("True (km)")
    axes[0].set_ylabel("Predicted (km)")
    fig.tight_layout(); fig.savefig(path, dpi=300); plt.close(fig)


# ----------------------------------------------------------------------------
# Word tables for Chapter 5
# ----------------------------------------------------------------------------
def _pm(m, s, d=3):
    return "n/a" if pd.isna(m) else (f"{m:.{d}f}" if pd.isna(s) else f"{m:.{d}f} ± {s:.{d}f}")


def write_word_tables(path, summary, wil, hyper, lodo_pooled, noise_summary, clf_summary, cm, pipeline, coverage):
    import docx
    from docx.shared import Pt

    doc = docx.Document()
    st = doc.styles["Normal"]; st.font.name = "Times New Roman"; st.font.size = Pt(10)

    def table(title, header, rows):
        doc.add_paragraph(title)
        t = doc.add_table(rows=1, cols=len(header)); t.style = "Table Grid"
        for i, h in enumerate(header):
            t.rows[0].cells[i].text = str(h)
            for r in t.rows[0].cells[i].paragraphs[0].runs: r.bold = True
        for row in rows:
            cells = t.add_row().cells
            for i, v in enumerate(row):
                cells[i].text = str(v)
        doc.add_paragraph("")

    doc.add_paragraph("Results tables generated by faultloc.run_all. Copy into Chapter 5 and renumber as needed.")
    if coverage is not None:
        table("Dataset composition: valid records per fault type and resistance level",
              ["Fault"] + [str(c) for c in coverage.columns], [[i] + list(r) for i, r in coverage.iterrows()])
    for config, label in [("B", "Configuration B (measurable features only)"),
                          ("A", "Configuration A (true fault resistance)"),
                          ("C", "Configuration C (estimated fault resistance)")]:
        s = summary[summary.config == config]
        if s.empty:
            continue
        table(f"Repeated 5 × {cfg.CV_REPEATS} cross-validation, {label}: mean ± SD over all folds",
              ["Fault", "Algorithm", "RMSE (km)", "MAE (km)", "MaxErr (km)", "NRMSE (%)", "R²", "Coverage"],
              [[r.fault, r.algo, _pm(r.RMSE_mean, r.RMSE_sd), _pm(r.MAE_mean, r.MAE_sd), _pm(r.MaxErr_mean, np.nan),
                _pm(r.NRMSE_mean, np.nan, 2), _pm(r.R2_mean, r.R2_sd), f"{r.coverage:.2f}"] for r in s.itertuples()])
    s = summary[summary.algo == "DE-SVR"].pivot(index="fault", columns="config", values="RMSE_mean")
    base = summary[summary.config == "RF0"].set_index("fault")["RMSE_mean"]
    table("DE-SVR RMSE (km) by feature configuration, with the first-iteration baseline",
          ["Fault", "RF, currents only"] + [f"DE-SVR, config. {c}" for c in s.columns],
          [[f, _pm(base.get(f, np.nan), np.nan)] + [_pm(s.loc[f, c], np.nan) for c in s.columns] for f in s.index])
    if len(wil):
        table("Wilcoxon signed-rank test, DE-SVR vs fixed-parameter SVR (paired folds)",
              ["Config.", "Fault", "DE-SVR RMSE", "SVR RMSE", "Folds DE better", "p-value", "Significant"],
              [[r.config, r.fault, f"{r.DE_SVR_RMSE:.3f}", f"{r.SVR_RMSE:.3f}", f"{r.folds_DE_better}/{r.folds}",
                f"{r.p_value:.4f}", "Yes" if r.significant else "No"] for r in wil.itertuples()])
    if len(hyper):
        h = hyper[hyper.config == "B"]
        table("DE-SVR hyperparameters selected in the outer folds, Configuration B: median (min to max)",
              ["Fault", "C", "ε", "γ"],
              [[r.fault, f"{r.C_median:.3g} ({r.C_min:.3g} to {r.C_max:.3g})",
                f"{r.epsilon_median:.3g} ({r.epsilon_min:.3g} to {r.epsilon_max:.3g})",
                f"{r.gamma_median:.3g} ({r.gamma_min:.3g} to {r.gamma_max:.3g})"] for r in h.itertuples()])
    if len(lodo_pooled):
        table("Leave-one-distance-out validation (pooled out-of-fold predictions)",
              ["Config.", "Fault", "Algorithm", "RMSE all (km)", "R² all", "RMSE interpolation (km)", "R² interpolation"],
              [[r.config, r.fault, r.algo, _pm(r.RMSE_all, np.nan), _pm(r.R2_all, np.nan),
                _pm(r.RMSE_interpolation, np.nan), _pm(r.R2_interpolation, np.nan)] for r in lodo_pooled.itertuples()])
    if len(noise_summary):
        cols = [c for c in noise_summary.columns if c not in ("training", "fault", "algo")]
        table("Mean RMSE (km) under measurement errors, Configuration B",
              ["Training", "Fault", "Algorithm"] + cols,
              [[r["training"], r["fault"], r["algo"]] + [_pm(r[c], np.nan) for c in cols] for _, r in noise_summary.iterrows()])
    if len(clf_summary):
        table("Fault type classifier: accuracy and macro F1",
              ["Condition", "Accuracy (mean ± SD)", "Macro F1"],
              [[r.level, _pm(r.accuracy_mean, r.accuracy_sd), _pm(r.macro_F1_mean, np.nan)] for r in clf_summary.itertuples()])
        table("Fault type classifier: confusion matrix summed over all folds (clean data)",
              [""] + list(cm.columns), [[i] + list(r) for i, r in cm.iterrows()])
    if pipeline is not None and len(pipeline):
        table("Complete pipeline (classifier followed by DE-SVR, Configuration B), five folds",
              ["Classification accuracy", "RMSE (km)", "MAE (km)", "MaxErr (km)", "R²"],
              [[_pm(pipeline.classification_accuracy.mean(), pipeline.classification_accuracy.std()),
                _pm(pipeline.RMSE.mean(), pipeline.RMSE.std()), _pm(pipeline.MAE.mean(), pipeline.MAE.std()),
                _pm(pipeline.MaxErr.mean(), np.nan), _pm(pipeline.R2.mean(), pipeline.R2.std())]])
    doc.save(path)
