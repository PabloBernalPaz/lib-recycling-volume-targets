# Provenance: extraction of the EverBatt 2023 data

These scripts document how the files in `data/everbatt2023/` and the EverBatt-derived values in
`data/regions/*/` were obtained. They are not needed to reproduce the results of the paper (the notebook reads the
CSV and JSON files directly).

| Script | Purpose |
|---|---|
| `uno_run.py` | Opens the EverBatt 2023 workbook in headless LibreOffice (UNO bridge), sets inputs, recalculates and reads cells |
| `extract_everbatt.py` | Runs EverBatt for each chemistry (NMC811, NMC622, NMC111, LFP; single-chemistry and 50/50 mixes) and each location preset (U.S., China, Korea) with the product prices of the study; writes `everbatt2023_runs_raw.json` |
| `extract_breakdown.py` | Same runs; extracts the itemised VCOP, FCOP and annualised capital cost; writes `everbatt2023_cost_breakdown.json` |
| `build_db.py`, `write_db.py` | Build the region parameter tables from the raw runs (originally written to Excel workbooks; the same values are now stored as CSV in `data/regions/`) |

Requirements: the EverBatt 2023 workbook (download from Argonne National Laboratory; not redistributed here) and
LibreOffice with its Python UNO bridge. The scripts contain the file paths of the original working environment
(`/tmp/...`); adjust them before use. Names follow EverBatt (e.g. `NMC(811)`); the paper and the CSV data use the
cathode notation NCM.
