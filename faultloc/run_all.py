"""
run_all.py
Runs the complete experimental programme of Chapter 4 and writes every table
and figure needed for Chapter 5.

Usage
  python -m faultloc.run_all --data dataset.csv                 full run
  python -m faultloc.run_all --data dataset.csv --quick         fast check (about 10 minutes)
  python -m faultloc.run_all --data dataset.csv --configs B     deployable configuration only

Outputs (folder results/ by default)
  results.xlsx            every table, including all fold-level results
  chapter5_tables.docx    the main tables formatted for the thesis
  fig_*.png               figures (black and white)
  run_log.txt             console output and software versions
"""

import argparse
import os
import platform
import time

import pandas as pd

from . import config as cfg
from . import evaluation as ev
from . import reporting as rp
from .features import load_dataset


def main():
    ap = argparse.ArgumentParser(description="Fault location: training and validation")
    ap.add_argument("--data", default="dataset.csv", help="dataset produced by faultloc.extract")
    ap.add_argument("--out", default="results")
    ap.add_argument("--configs", default="A,B,C", help="feature configurations to evaluate")
    ap.add_argument("--quick", action="store_true", help="fewer repeats and DE generations")
    ap.add_argument("--zips", default=None, help="ETAP archive folder, for the three-phase analysis")
    args = ap.parse_args()

    os.makedirs(args.out, exist_ok=True)
    log_lines = []

    def log(msg=""):
        print(msg, flush=True)
        log_lines.append(str(msg))

    import numpy, scipy, sklearn
    log(f"Python {platform.python_version()}, numpy {numpy.__version__}, scipy {scipy.__version__}, "
        f"scikit-learn {sklearn.__version__}, pandas {pd.__version__}; seed {cfg.SEED}"
        + ("; QUICK MODE (not for reporting)" if args.quick else ""))
    t0 = time.time()
    data = load_dataset(args.data)
    configs = [c.strip() for c in args.configs.split(",") if c.strip()]
    log(f"Records: {len(data)}  " + str(data.fault_type.value_counts().reindex(cfg.FAULT_TYPES).to_dict()))
    coverage = (data.groupby(["fault_type", "resistance_ohm"]).size().unstack(fill_value=0)
                .reindex(index=cfg.FAULT_TYPES, fill_value=0))
    coverage["Total"] = coverage.sum(axis=1)
    coverage.loc["Total"] = coverage.sum(axis=0)

    log("\n[1/7] Repeated stratified cross-validation with nested DE tuning")
    folds, hyper, rf_err = ev.repeated_cv(data, configs, args.quick, log)
    summary = ev.summarise_cv(folds)
    hyper_sum = ev.summarise_hyperparameters(hyper)
    wil = ev.wilcoxon_de_vs_svr(folds)

    log("\n[2/7] Leave-one-distance-out validation")
    lodo_rows, lodo_pooled = ev.leave_one_distance_out(data, configs, args.quick, log)

    log("\n[3/7] Noise robustness, clean training")
    noise_clean = ev.noise_robustness(data, augment=False, quick=args.quick, progress=log)
    log("\n[4/7] Noise robustness, noise-augmented training")
    noise_aug = ev.noise_robustness(data, augment=True, quick=args.quick, progress=log)
    noise_summary = ev.summarise_noise(pd.concat([noise_clean, noise_aug]))

    log("\n[5/7] Fault type classifier")
    clf_summary, cm = ev.classifier_evaluation(data, args.quick)

    log("\n[6/7] Complete pipeline")
    pipeline = ev.pipeline_evaluation(data, args.quick, log)

    lll_pts = lll_loo = None
    if args.zips:
        from . import lll
        lll_pts, spread = lll.bolted_currents(args.zips)
        lll_loo, lll_fit = lll.leave_one_out(lll_pts)
        lll_pts = lll_pts.assign(**{k: v for k, v in lll_fit.items()})
        log(f"\nThree-phase faults: current spread across resistance folders {spread:.6f} kA; fit {lll_fit}")

    log("\n[7/7] Figures and tables")
    oof = ev.out_of_fold_predictions(data, "B", "DE-SVR", args.quick)
    rp.fig_correlation(data, os.path.join(args.out, "fig_feature_correlation.png"))
    main_cfg = "B" if "B" in configs else configs[0]
    rp.fig_cv_rmse(summary, main_cfg, os.path.join(args.out, f"fig_cv_rmse_config{main_cfg}.png"))
    rp.fig_lodo(lodo_rows, main_cfg, os.path.join(args.out, f"fig_lodo_desvr_config{main_cfg}.png"))
    rp.fig_noise(noise_summary, "clean", os.path.join(args.out, "fig_noise_clean_training.png"))
    rp.fig_noise(noise_summary, "noise-augmented", os.path.join(args.out, "fig_noise_augmented_training.png"))
    rp.fig_true_vs_predicted(oof, os.path.join(args.out, "fig_true_vs_predicted_desvr.png"))

    rp.write_excel(os.path.join(args.out, "results.xlsx"), {
        "Dataset": coverage, "CV summary": summary, "Wilcoxon DE vs SVR": wil,
        "DE hyperparameters": hyper_sum, "Rf estimation error": rf_err,
        "LODO pooled": lodo_pooled, "LODO per distance": lodo_rows,
        "Noise RMSE": noise_summary, "Classifier": clf_summary, "Confusion matrix": cm,
        "Pipeline": pipeline, "CV all folds": folds, "DE params all folds": hyper,
        "Out-of-fold predictions": oof, "LLL bolted points": lll_pts, "LLL leave-one-out": lll_loo})
    rp.write_word_tables(os.path.join(args.out, "chapter5_tables.docx"), summary, wil, hyper_sum,
                         lodo_pooled, noise_summary, clf_summary, cm, pipeline, coverage)

    log("\nKey results, Configuration " + main_cfg)
    log(summary[summary.config == main_cfg][["fault", "algo", "RMSE_mean", "RMSE_sd", "R2_mean", "coverage"]].to_string(index=False))
    log("\nDE-SVR leave-one-distance-out:")
    log(lodo_pooled[lodo_pooled.algo == "DE-SVR"].to_string(index=False))
    log("\nClassifier:\n" + clf_summary.to_string(index=False))
    log(f"\nPipeline RMSE: {pipeline.RMSE.mean():.3f} km, classification accuracy {pipeline.classification_accuracy.mean():.3f}")
    log(f"\nFinished in {(time.time() - t0) / 60:.1f} minutes. Results in {args.out}/")
    with open(os.path.join(args.out, "run_log.txt"), "w") as f:
        f.write("\n".join(log_lines))


if __name__ == "__main__":
    main()
