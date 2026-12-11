"""
config.py
Shared settings for the fault location study. Every value used in Chapter 4
of the thesis is defined here once, so the text and the code cannot drift apart.
"""

# ----------------------------------------------------------------------------
# Reproducibility
# ----------------------------------------------------------------------------
SEED = 42

# ----------------------------------------------------------------------------
# ETAP report layout (Section 4.4)
# ----------------------------------------------------------------------------
# Order of the numeric values on the "Total" row of an ETAP short-circuit
# report (substation contribution). Edit only if your ETAP version differs.
# The unbalanced-fault reports (LG, LL, LLG) give magnitude and angle for every
# phase voltage and phase current, followed by the three sequence currents.
REPORT_VALUE_ORDER = [
    "Va_pct", "Va_ang", "Vb_pct", "Vb_ang", "Vc_pct", "Vc_ang",
    "Ia_kA", "Ia_ang", "Ib_kA", "Ib_ang", "Ic_kA", "Ic_ang", "I1_kA", "I2_kA", "I0_kA",
]
TOTAL_ROW_KEYWORD = "Total"

# Report file name -> fault type. Checked as regular expressions, most specific first.
REPORT_FAULT_PATTERNS = [
    (r"Short-Circuit\s+LLG\s+Report", "LLG"),
    (r"Short-Circuit\s+LL\s+Report", "LLF"),
    (r"Short-Circuit\s+LG\s+Report", "LGF"),
    (r"Short-Circuit\s+Report", "LLL"),
]
# Report files to ignore (ETAP also writes summary sheets)
REPORT_SKIP_WORDS = ["Summary"]

# If a report is not inside a folder labelled with a resistance (e.g. "20 ohms/"),
# treat it as a bolted fault (0 ohm). The extraction log records every such case.
DEFAULT_RESISTANCE_IF_UNLABELLED = 0.0

# Designed simulation grid (Tables 4.3 and 4.4)
DESIGN_DISTANCES_KM = [0.11, 1.10, 4.10, 7.30, 8.60, 9.60, 11.10]
DESIGN_RESISTANCES_OHM = [0, 5, 10, 20, 30, 40, 50]
FAULT_TYPES = ["LGF", "LLF", "LLG"]
# Three-phase (LLL) runs: in the ETAP study case the fault impedance was applied
# to the unbalanced faults only, so every resistance folder holds the same bolted
# three-phase current, and the three-phase report has no phase angles or
# sequence currents. LLL is therefore not part of the machine learning study;
# it is analysed separately from its bolted currents (faultloc.lll).
EXCLUDED_ARCHIVES = ["110m.zip"]
# Report folders whose contents duplicate another folder. In 4.1km.zip the
# "5 ohms" reports carry exactly the values of the "10 ohms" reports; the
# values fit the 10 ohm position in the current-versus-resistance sequence.
EXCLUDED_FOLDERS = [("4.1km.zip", "5 ohms/")]   # identical copy of 1100m.zip (same fault bus, same values)

# ----------------------------------------------------------------------------
# Features (Section 4.5)
# ----------------------------------------------------------------------------
RAW_MAGNITUDES = ["Va_pct", "Vb_pct", "Vc_pct", "Ia_kA", "Ib_kA", "Ic_kA", "I0_kA", "I1_kA", "I2_kA"]
RAW_ANGLES = ["Ia_ang", "Ib_ang", "Ic_ang"]
# Angle feature: angle of the faulted-phase current, phase A for LGF and
# phase B for LLF and LLG (Ia is zero in those faults). The distance models
# are trained per fault type, so the choice is fixed for each model.
DERIVED = ["I0_I1", "I2_I1", "I_total", "V_dep", "V_avg", "cos_If", "sin_If"]
ALL_FEATURES = RAW_MAGNITUDES + DERIVED                 # 16 features (voltages are fault-bus values)
# Quantities a relay at the substation records. On the radial, unloaded feeder the
# current at the faulted bus equals the feeder current at the substation; the
# ETAP voltages are fault-bus values and are therefore excluded.
MEASURABLE_FEATURES = ["Ia_kA", "Ib_kA", "Ic_kA", "I0_kA", "I1_kA", "I2_kA",
                       "I0_I1", "I2_I1", "I_total", "cos_If", "sin_If"]   # 11 features, Configuration B
CURRENT_ONLY_FEATURES = ["Ia_kA", "Ib_kA", "Ic_kA", "I0_kA", "I1_kA", "I2_kA"]  # first iteration
EPS = 1e-6

# ----------------------------------------------------------------------------
# Models (Section 4.6)
# ----------------------------------------------------------------------------
RF_TREES = 300
ANN_LAYERS = (64, 32, 16)
SVR_FIXED = dict(C=100.0, epsilon=0.1, gamma="scale")
DE_BOUNDS_LOG10 = {"C": (-1.0, 4.0), "epsilon": (-3.0, 0.0), "gamma": (-4.0, 1.0)}
DE_POPSIZE = 6
DE_MAXITER = 20
DE_TOL = 5e-3
DE_INNER_FOLDS = 3
CLASSIFIER = dict(C=100.0, gamma="scale")
ALGORITHMS = ["RF", "ANN", "SVR", "TS-FIS", "DE-SVR"]

# ----------------------------------------------------------------------------
# Validation (Section 4.7)
# ----------------------------------------------------------------------------
CV_FOLDS = 5
CV_REPEATS = 10
WILCOXON_ALPHA = 0.05

# Noise robustness (Section 4.7.6, Table 4.8)
IT_ERROR_LEVELS = [(1.0, 1.0), (3.0, 2.0), (5.0, 3.0)]   # (magnitude %, angle deg)
SNR_LEVELS_DB = [40, 30, 20]
NOISE_REPEATS = 100
AUGMENT_COPIES = 5
AUGMENT_LEVEL = (3.0, 2.0)
