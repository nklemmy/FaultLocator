"""
lll.py
Three-phase faults (Section 4.3.4). The ETAP study case applied the fault
impedance to unbalanced faults only, so each distance has one bolted
three-phase current, reported without phase angles or sequence currents.
These six points are analysed with the single-ended impedance relation
|Z| = V_ph / |I_3ph| = |Z_s + d z_1|, fitted as a straight line in distance and
checked by leave-one-distance-out.
"""
import io
import os
import zipfile

import numpy as np
import pandas as pd

from . import config as cfg
from .extract import distance_from_name, read_report

V_PH_KV = 33.0 / np.sqrt(3.0)


def bolted_currents(zip_dir):
    rows = []
    for zname in sorted(os.listdir(zip_dir)):
        if not zname.lower().endswith(".zip") or zname in cfg.EXCLUDED_ARCHIVES:
            continue
        dist = distance_from_name(zname)
        with zipfile.ZipFile(os.path.join(zip_dir, zname)) as z:
            for m in z.namelist():
                if not m.endswith("Untitled.SA2S - Short-Circuit Report.xls"):
                    continue
                sheet = read_report(z.read(m), m)
                for _, r in sheet.iterrows():
                    v = [x for x in r if str(x) != "nan"]
                    if len(v) > 3 and str(v[1]).strip() == "Total":
                        rows.append(dict(distance_km=dist, folder=m.split("/")[0], I3ph_kA=float(v[3])))
                        break
    df = pd.DataFrame(rows)
    spread = df.groupby("distance_km")["I3ph_kA"].agg(lambda s: s.max() - s.min())
    pts = df.groupby("distance_km")["I3ph_kA"].first().reset_index()
    pts["Z_ohm"] = V_PH_KV / pts["I3ph_kA"]
    return pts, float(spread.max())


def leave_one_out(pts):
    d, z = pts["distance_km"].values, pts["Z_ohm"].values
    rows = []
    for k in range(len(d)):
        m = np.arange(len(d)) != k
        b, a = np.polyfit(d[m], z[m], 1)
        rows.append(dict(held_out_km=d[k], predicted_km=(z[k] - a) / b, error_km=(z[k] - a) / b - d[k]))
    out = pd.DataFrame(rows)
    b, a = np.polyfit(d, z, 1)
    fit = dict(slope_ohm_per_km=b, intercept_ohm=a, r2=float(np.corrcoef(d, z)[0, 1] ** 2),
               LOO_RMSE_km=float(np.sqrt(np.mean(out.error_km ** 2))), LOO_MaxErr_km=float(out.error_km.abs().max()))
    return out, fit
