"""
extract.py
Builds the labelled fault dataset from the ETAP short-circuit reports
(Section 4.4 of the thesis).

Input
  A folder containing one ZIP archive per fault distance, for example
  110m.zip, 1100m.zip, 4.1km.zip ... 11.1km.zip. Inside each archive the
  reports are grouped in folders named by fault resistance (for example
  "20 ohms/") and each report file name identifies the fault type
  ("Short-Circuit LG Report", "Short-Circuit LL Report",
   "Short-Circuit LLG Report", "Short-Circuit Report" for three-phase).

Output
  dataset.csv          one row per valid ETAP run
  extraction_log.csv   one row per report found, with status and reason
  grid_coverage.csv    valid runs per fault type and resistance (Table 4.5)

Usage
  python -m faultloc.extract --zips path/to/zip_folder --out dataset.csv
"""

import argparse
import io
import os
import re
import zipfile

import numpy as np
import pandas as pd

from . import config as cfg


# ----------------------------------------------------------------------------
# Parsing helpers
# ----------------------------------------------------------------------------
def distance_from_name(name):
    """'110m.zip' -> 0.11, '1100m.zip' -> 1.1, '4.1km.zip' -> 4.1 (km)."""
    base = os.path.splitext(os.path.basename(name))[0].lower().replace(" ", "")
    m = re.fullmatch(r"(\d+(?:\.\d+)?)(km|m)", base)
    if not m:
        return None
    value = float(m.group(1))
    return round(value / 1000.0, 4) if m.group(2) == "m" else value


def fault_type_from_name(member):
    fname = os.path.basename(member)
    for pattern, ftype in cfg.REPORT_FAULT_PATTERNS:
        if re.search(pattern, fname, re.IGNORECASE):
            return ftype
    return None


def resistance_from_path(member):
    """Reads the resistance from the folder name, e.g. '20 ohms/...' -> 20.0."""
    for part in member.replace("\\", "/").split("/")[:-1]:
        m = re.search(r"(\d+(?:\.\d+)?)\s*oh", part, re.IGNORECASE)
        if m:
            return float(m.group(1)), True
    return cfg.DEFAULT_RESISTANCE_IF_UNLABELLED, False


def read_report(raw_bytes, member):
    """Reads an .xls or .xlsx report into a DataFrame without headers."""
    engine = "xlrd" if member.lower().endswith(".xls") else "openpyxl"
    return pd.read_excel(io.BytesIO(raw_bytes), header=None, engine=engine)


def total_row_values(sheet):
    """Returns the numeric values of the substation 'Total' row.

    ETAP places the values either on the same row as the 'Total' label or on
    the row directly below it, depending on the fault type. Both are checked,
    and the row with the expected number of values is used.
    """
    n_expected = len(cfg.REPORT_VALUE_ORDER)
    labels = sheet.astype(str).apply(lambda col: col.str.contains(cfg.TOTAL_ROW_KEYWORD, case=False, na=False))
    hits = np.where(labels.any(axis=1).values)[0]
    if len(hits) == 0:
        return None, "no 'Total' row found"
    idx = hits[0]
    for row in (idx, idx + 1):
        if row >= len(sheet):
            continue
        nums = pd.to_numeric(sheet.iloc[row], errors="coerce").dropna().values
        if len(nums) >= n_expected:
            return nums[:n_expected], None
    found = max(len(pd.to_numeric(sheet.iloc[r], errors="coerce").dropna())
                for r in (idx, idx + 1) if r < len(sheet))
    return None, f"'Total' row has {found} numeric values, {n_expected} expected"


def physical_checks(rec):
    """Plausibility checks. Returns a list of warnings (empty if all fine)."""
    w = []
    for v in ("Va_pct", "Vb_pct", "Vc_pct"):
        if not (0.0 <= rec[v] <= 200.0):
            w.append(f"{v}={rec[v]:.1f}% outside 0 to 200%")
    for c in ("Ia_kA", "Ib_kA", "Ic_kA", "I0_kA", "I1_kA", "I2_kA"):
        if rec[c] < 0:
            w.append(f"{c} negative")
    i1 = abs(rec["I1_kA"]) + cfg.EPS
    if rec["fault_type"] in ("LLF", "LLL") and abs(rec["I0_kA"]) / i1 > 0.05:
        w.append("zero-sequence current present in an ungrounded fault")
    if rec["fault_type"] in ("LGF", "LLG") and abs(rec["I0_kA"]) / i1 < 1e-3:
        w.append("no zero-sequence current in a ground fault")
    if rec["fault_type"] == "LLL" and abs(rec["I2_kA"]) / i1 > 0.05:
        w.append("negative-sequence current present in a balanced fault")
    return w


# ----------------------------------------------------------------------------
# Main extraction
# ----------------------------------------------------------------------------
def extract(zip_dir):
    records, log = [], []
    zips = sorted(f for f in os.listdir(zip_dir) if f.lower().endswith(".zip"))
    if not zips:
        raise SystemExit(f"No ZIP archives found in {zip_dir}")
    for zname in zips:
        if zname in cfg.EXCLUDED_ARCHIVES:
            log.append(dict(archive=zname, member="", status="skipped",
                            reason="archive is a copy of another distance (see config.EXCLUDED_ARCHIVES)"))
            continue
        dist = distance_from_name(zname)
        if dist is None:
            log.append(dict(archive=zname, member="", status="skipped", reason="distance not readable from archive name"))
            continue
        with zipfile.ZipFile(os.path.join(zip_dir, zname)) as z:
            for member in z.namelist():
                if not member.lower().endswith((".xls", ".xlsx")):
                    continue
                if any(w.lower() in member.lower() for w in cfg.REPORT_SKIP_WORDS):
                    continue
                entry = dict(archive=zname, member=member, distance_km=dist)
                if any(zname == a and member.startswith(f) for a, f in cfg.EXCLUDED_FOLDERS):
                    log.append({**entry, "status": "excluded", "reason": "folder duplicates another resistance folder (see config.EXCLUDED_FOLDERS)"})
                    continue
                ftype = fault_type_from_name(member)
                if ftype is None:
                    log.append({**entry, "status": "skipped", "reason": "fault type not recognised in file name"})
                    continue
                res, labelled = resistance_from_path(member)
                entry.update(fault_type=ftype, resistance_ohm=res)
                if ftype not in cfg.FAULT_TYPES:
                    log.append({**entry, "status": "skipped",
                                "reason": "three-phase report: no fault impedance applied and no phase quantities (analysed by faultloc.lll)"})
                    continue
                try:
                    sheet = read_report(z.read(member), member)
                except Exception as exc:  # unreadable or corrupt file
                    log.append({**entry, "status": "excluded", "reason": f"file could not be read: {exc}"})
                    continue
                values, problem = total_row_values(sheet)
                if values is None:
                    log.append({**entry, "status": "excluded", "reason": problem})
                    continue
                rec = dict(distance_km=dist, resistance_ohm=res, fault_type=ftype)
                rec.update(dict(zip(cfg.REPORT_VALUE_ORDER, map(float, values))))
                warnings = physical_checks(rec)
                note = "" if labelled else "resistance folder not labelled; bolted fault assumed"
                log.append({**entry, "status": "valid", "reason": "; ".join(filter(None, [note] + warnings))})
                records.append(rec)
    data = pd.DataFrame(records)
    logdf = pd.DataFrame(log)
    if not data.empty:
        dup = data.duplicated(["distance_km", "resistance_ohm", "fault_type"], keep="first")
        if dup.any():
            data = data[~dup]
            logdf.loc[logdf.status.eq("valid") & logdf.duplicated(["distance_km", "resistance_ohm", "fault_type"], keep="first"),
                      ["status", "reason"]] = ["excluded", "duplicate of an earlier report"]
        data = data.sort_values(["fault_type", "distance_km", "resistance_ohm"]).reset_index(drop=True)
    return data, logdf


def grid_coverage(data):
    """Valid runs per fault type and resistance level (Table 4.5 of the thesis)."""
    tab = (data.groupby(["fault_type", "resistance_ohm"]).size()
           .unstack(fill_value=0)
           .reindex(index=cfg.FAULT_TYPES, columns=cfg.DESIGN_RESISTANCES_OHM, fill_value=0))
    tab["Total"] = tab.sum(axis=1)
    tab.loc["Total"] = tab.sum(axis=0)
    return tab


def missing_runs(data):
    """Designed runs (distance x resistance x fault type) with no valid record."""
    have = set(zip(data.distance_km.round(3), data.resistance_ohm.round(3), data.fault_type))
    rows = [dict(fault_type=f, distance_km=d, resistance_ohm=r)
            for f in cfg.FAULT_TYPES for d in cfg.DESIGN_DISTANCES_KM for r in cfg.DESIGN_RESISTANCES_OHM
            if (round(d, 3), round(float(r), 3), f) not in have]
    return pd.DataFrame(rows)


def main():
    ap = argparse.ArgumentParser(description="Extract the ETAP fault dataset")
    ap.add_argument("--zips", required=True, help="folder containing the per-distance ZIP archives")
    ap.add_argument("--out", default="dataset.csv")
    args = ap.parse_args()

    data, logdf = extract(args.zips)
    outdir = os.path.dirname(os.path.abspath(args.out))
    data.to_csv(args.out, index=False)
    logdf.to_csv(os.path.join(outdir, "extraction_log.csv"), index=False)
    cov = grid_coverage(data)
    cov.to_csv(os.path.join(outdir, "grid_coverage.csv"))
    miss = missing_runs(data)
    miss.to_csv(os.path.join(outdir, "missing_runs.csv"), index=False)

    n_design = len(cfg.FAULT_TYPES) * len(cfg.DESIGN_DISTANCES_KM) * len(cfg.DESIGN_RESISTANCES_OHM)
    print(f"Valid records: {len(data)} of {n_design} designed runs")
    print(logdf.status.value_counts().to_string())
    print("\nValid records per fault type and resistance (Table 4.5):")
    print(cov.to_string())
    if len(miss):
        print(f"\n{len(miss)} designed runs have no valid record; see missing_runs.csv and extraction_log.csv")
    warn = logdf[(logdf.status == "valid") & logdf.reason.astype(str).str.len().gt(0)]
    if len(warn):
        print(f"{len(warn)} valid records carry warnings; see extraction_log.csv")


if __name__ == "__main__":
    main()
