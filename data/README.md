# Data

- `dataset.csv`: 120 fault records (LGF, LLF and LLG) extracted from the ETAP short-circuit reports of the 33 kV ECG Krobo District feeder, at six distances (1.1 km to 11.1 km) and fault resistances from 0 to 50 ohm.
- `extraction_log.csv`: status of every report found in the ETAP archives, with the reason for each exclusion.
- `missing_runs.csv`: planned runs that produced no valid record, for re-simulation in ETAP.

The ETAP archives themselves (`110m.zip`, `1100m.zip`, `4.1km.zip`, `7.3km.zip`, `8.6km.zip`, `9.6km.zip`, `11.1km.zip`) are not included in this repository. Place them in one folder to rebuild the dataset (see the main README).
