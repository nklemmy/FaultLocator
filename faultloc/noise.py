"""
noise.py
Measurement error models for the robustness analysis (Section 4.7.6).
Noise is applied to the raw quantities; the derived features are then
recomputed, as a measuring device would do.
"""

import numpy as np

from . import config as cfg
from .features import add_derived_features


def transformer_error(df, magnitude_pct, angle_deg, rng):
    """Uniform ratio errors on every magnitude and a phase error on the current angle,
    representing protection-class CT and VT errors (IEC 61869: 5P, 10P, 3P)."""
    d = df.copy()
    for c in cfg.RAW_MAGNITUDES:
        d[c] = d[c] * (1.0 + rng.uniform(-magnitude_pct, magnitude_pct, len(d)) / 100.0)
    for a in cfg.RAW_ANGLES:
        d[a] = d[a] + rng.uniform(-angle_deg, angle_deg, len(d))
    return add_derived_features(d)


def gaussian_noise(df, snr_db, rng, reference_rms):
    """Additive zero-mean Gaussian noise at the given signal-to-noise ratio."""
    d = df.copy()
    factor = 10.0 ** (snr_db / 20.0)
    for c in cfg.RAW_MAGNITUDES:
        d[c] = d[c] + rng.normal(0.0, reference_rms[c] / factor, len(d))
    # Phase noise equivalent to the same SNR on a phasor (radians -> degrees)
    for a in cfg.RAW_ANGLES:
        d[a] = d[a] + rng.normal(0.0, np.degrees(1.0 / factor), len(d))
    return add_derived_features(d)


def noise_levels():
    """All corruption levels in the order they are reported (Table 4.8)."""
    levels = [("transformer", m, a, f"CT/VT {m:g}% / {a:g}°") for m, a in cfg.IT_ERROR_LEVELS]
    levels += [("gaussian", s, None, f"SNR {s} dB") for s in cfg.SNR_LEVELS_DB]
    return levels


def corrupt(df, level, rng, reference_rms):
    kind, p1, p2, _ = level
    if kind == "transformer":
        return transformer_error(df, p1, p2, rng)
    return gaussian_noise(df, p1, rng, reference_rms)


def reference_rms(df):
    return {c: float(np.sqrt(np.mean(df[c] ** 2))) for c in cfg.RAW_MAGNITUDES}
