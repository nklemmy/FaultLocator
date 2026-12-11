# FaultLocator

Code, data and hardware design files for the MPhil thesis *Design and Implement a Machine Learning-Based Device for Fault Location in Distribution Network* (Kwame Nkrumah University of Science and Technology).

The study estimates the distance to a fault on the 33 kV ECG feeder supplied from the Okwanya Switching Station (Krobo District) from the currents a relay at the substation records. Five algorithms are compared: Random Forest, a multilayer perceptron, support vector regression (SVR), a Takagi-Sugeno fuzzy inference system and SVR tuned by Differential Evolution (DE-SVR). A relay data gateway collects fault records from SEL and Siemens SIPROTEC relays so the models can be tested on real faults.

## Repository layout

| Path | Contents |
|---|---|
| `faultloc/` | Python package: data extraction, features, models, validation, reporting (thesis Sections 4.4 to 4.8) |
| `data/` | Extracted dataset, extraction log and list of missing runs |
| `results/` | Every table and figure used in Chapter 5 (`results.xlsx`, `fig_*.png`, `run_log.txt`) |
| `hardware/relay_gateway/` | KiCad project of the relay data gateway (routed), schematic PDF, bill of materials, Gerber and drill files in `fab/`, routing scripts in `tools/router/`, design notes |
| `hardware/enclosure/` | OpenSCAD source and STL files of the 3D-printed enclosure |
| `tests/` | Generator of synthetic ETAP archives for testing the code only |

## Modules

| Module | Purpose |
|---|---|
| `config.py` | Every setting used in Chapter 4 (simulation grid, features, model settings, validation and noise parameters) |
| `extract.py` | Reads the ETAP report archives, checks each report and writes the dataset and extraction log |
| `features.py` | Derived features, feature configurations A, B and C, removal of constant features, scaling |
| `models.py` | Random Forest, ANN, SVR, TS-FIS, DE-SVR and the fault type classifier |
| `noise.py` | Instrument transformer and Gaussian measurement error models |
| `evaluation.py` | Repeated cross-validation with nested DE tuning, leave-one-distance-out, Wilcoxon test, noise robustness, classifier and pipeline evaluation |
| `lll.py` | Impedance-based analysis of the bolted three-phase faults |
| `reporting.py` | Excel workbook, Word tables and black-and-white figures |
| `run_all.py` | Runs the complete experimental programme |

## Reproducing the results

Requires Python 3.10 or later.

    git clone https://github.com/nklemmy/FaultLocator.git
    cd FaultLocator
    pip install -r requirements.txt

Rebuild the dataset from the ETAP archives (not included; see `data/README.md`):

    python -m faultloc.extract --zips path/to/etap_archives --out dataset.csv

Run every experiment and write the tables and figures of Chapter 5:

    python -m faultloc.run_all --data dataset.csv --zips path/to/etap_archives --out results

A full run takes about 25 minutes on two CPU cores. `--quick` gives a fast check (not for reporting), and `--configs B` runs the deployable configuration only. The random seed is fixed (42), so the results in `results/` are reproduced exactly with the library versions listed in `results/run_log.txt`.

## Hardware status

The gateway schematic is complete and its connections have been checked against the design netlist. The four-layer 120 x 90 mm board is fully routed and passes the KiCad design rule check with no unconnected items and no clearance errors; Gerber, drill and pick-and-place files are in `hardware/relay_gateway/fab/`. The board has not yet been fabricated or bench tested. See `hardware/relay_gateway/NOTES.md` for the items to review before ordering.

## Citation

If you use this work, please cite the thesis. The version that produced the published results is tagged `v1.0-thesis`.

Repository: https://github.com/nklemmy/FaultLocator
