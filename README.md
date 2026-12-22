# Volume-based recycling targets and technology choice for lithium-ion batteries

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25458835.svg)](https://doi.org/10.5281/zenodo.25458835)

Code and data accompanying the article

> Bernal, P., Herrera-León, S., Miranda-González, P., Rahimpour, S. *Volume-Based Recycling Targets and Technology
> Choice: A Chemistry–Technology-Disaggregated Optimization Model for Lithium-Ion Battery Recycling.* (under review)

The repository contains a bi-objective mixed-integer linear programming (MILP) model of a lithium-ion battery (LIB)
recycling system, the input data with the source of every value, and a Jupyter notebook that reproduces all results,
tables and figures of the article and its Supplementary Material.

## The model in brief

End-of-life NCM and LFP battery packs are collected at collection centres and processed by a pyrometallurgical (Pyro)
and/or a hydrometallurgical (Hydro) route; the recovered materials are sold at consumption points. Under a volume-based
recycling target ρ (share of available packs that must be processed, Eq. 5) the model minimises

- **f1**, the annual net cost (processing, battery purchase or gate fee, packaging, transport, fixed plant and
  collection-centre costs, minus material revenue), and
- **f2**, a normalised weighted environmental indicator (water, CO2, energy, NOx, SOx),

with the ε-constraint method. Each impact is scaled between its lowest and highest value in a payoff table that holds
the solutions of min f1 and of min τ_e for the five impacts. There is one payoff table per data set (region, NCM grade,
scenario or perturbation), target ρ and form of Eq. 5, so all five categories always enter f2 (f2 = 0 at ρ = 0). The
Morris analysis keeps the references of the base case for all samples. The cost bounds ε_k (k = 0 to 10) are evenly spaced between
the minimum f1 and the lowest f1 among the solutions that minimise f2, so the upper bound does not include the fixed
cost of plants or centres open without use. The sweep itself has no lexicographic stage. Process data (costs, recovery efficiencies, environmental factors, pack composition)
come from EverBatt 2023 (Argonne National Laboratory) for three location presets (US, China, Korea).

## Repository structure

```
data/                        model inputs (CSV) with sources; see data/README.md
  regions/<US|China|Korea>/  parameters, supply, composition, recoveries, impacts, prices, distances
  everbatt2023/              raw EverBatt 2023 run outputs (JSON)
  sensitivity_ranges.csv     ranges, type and sources of the sensitivity factors
  references.csv             full references with DOI
src/librecycle/
  model.py                   MILP, ε-constraint, KPIs, sensitivity jobs, net cost per LIB-pack, SM tables
  figures.py                 manuscript figures (Figs. 2-5) and SM figures
  tables.py                  manuscript Tables 2-3 (CSV + LaTeX body)
  flowsheets.py              process flowsheets of the four chemistry × technology routes (Figs. A.1 and A.2)
  parallel.py                process-based parallel execution
notebooks/reproduce_paper.ipynb   runs everything and writes results/
tools/everbatt_extraction/   provenance scripts used to extract the data from EverBatt 2023
results/                     outputs of the notebook (CSV, Excel, and figures as PDF and SVG)
```

## How to reproduce the results

1. Use any Python ≥ 3.10 (your usual installation, Anaconda, or a new environment) with the packages in
   `requirements.txt`. Two options:
   - Your current Python: open the notebook with it. Its first cell (section 0) checks the packages and lists any
     that are missing or too old; set `INSTALL_MISSING = True` in that cell to install them into that same Python.
   - A separate environment, for example:
     ```
     conda create -n librecycle python=3.12 -y
     conda activate librecycle
     pip install -r requirements.txt
     ```
   The model is solved with Gurobi. The free size-limited licence that comes with `pip install gurobipy` is
   sufficient for this model; an academic licence works as well.
2. Open `notebooks/reproduce_paper.ipynb` and run all cells. The notebook uses all CPU cores (one Gurobi thread per
   process); set the environment variable `LIBRECYCLE_WORKERS` to limit them. A full run takes about 2 min on 2 CPU cores (under 1 min on 32)
   and scales down roughly with the number of cores. Setting `QUICK = True` in the set-up cell (right after section 0) runs a reduced
   version of every step in under 1 min on 2 cores (for checking the installation only; not the paper results).
3. Results are written to `results/`. The file `results/ENVIRONMENT.txt` records the software versions and run time.
   The bootstrap confidence intervals of the Morris analysis (columns `mu_star_conf_*` of `morris_all_eq.csv`) are
   resampled and change slightly in every run; they are not used in the article.

## Correspondence between the notebook and the article

| Notebook section | Output files (`results/`) | Article |
|---|---|---|
| 2 Base case | `pareto_base.csv`, `payoff_base.csv`, `vars_base.csv`, `fig3_configurations_data.csv` | §3.1–3.2, Figs. 2, 3, 5 |
| 3 Eq. (5) as `=` vs `≥` | `eq_vs_geq_summary.csv` | Discussion, Figs. 2b and 2d |
| 4 Uncertainty analysis (techno-economic and environmental parameters) | `tornado_raw_eq.csv`, `morris_all_eq.csv` | §3.3, Fig. 4 |
| 4.1 Fixed costs at the cost optimum | `fixed_cost_bounds_k0.csv` | §3.3 |
| 5 Scenario sweeps (structural parameters) | `design_sweep_eq.csv`, `figures_SM/figS_design_sweeps_eq.pdf` | SM |
| 5.1 Payment for LFP packs | `fee_lfp_sweep_k0.csv` | Discussion, SM Table S13 |
| 6 Weighting schemes | `weight_grid_eq.csv`, `weight_grid_detail_eq.csv` | §3.3, SM Table S14 |
| 6.1 Normalisation references of f2 | `table_normalization_robustness.csv` (and LaTeX body) | §3.3, SM Table S15 |
| 7 NCM grade scenarios | `NCM_variants_summary_k0.csv` | SM |
| 8 Net cost per LIB-pack and threshold target | `switching_rule_thresholds.csv` | §3.2 |
| 9 Tables | `tables_paper/` (Tables 2–3), `tables_SM.xlsx`, `table_*.csv` | Tables 2–3, SM |
| 10 Figures | `figures_paper/`, `figures_SM/` | Figs. 2–5, SM |

Fig. 1 (network schemes) is a drawing and is not generated by the code.

## Sensitivity analysis design

Parameters are split into two groups (column `type` of `data/sensitivity_ranges.csv`, values `empirical` and `design`):

- Techno-economic and environmental parameters (`empirical`: costs, prices, battery fees, recovery efficiencies, impact factors) describe uncertain
  real-world values. Each range is taken from the literature (e.g. ±50 % accuracy of plant cost estimates in
  Gonzales-Calienes et al., 2023; ±50 % metal prices as in Nguyen-Tien et al., 2022). They enter the Tornado and Morris analyses.
- Structural parameters (`design`: supply volume, chemistry mix, distance scale) define the case study. They are explored in
  one-at-a-time scenario sweeps and are kept out of the Morris ranking, which depends on the width of the ranges.

## Changes in version 1.2.0 (since 1.1.0)

- Normalisation of f2: the lowest and highest value of each impact come from a payoff table (solutions of min f1 and of
  min τ_e for the five impacts), one per data set, target ρ and form of Eq. 5 (`payoff_base.csv`).
- Upper cost bound ε_10: the lowest f1 among the solutions that minimise f2, so a plant or centre left open without use
  does not raise it.
- Fig. 5 shows only the five environmental impacts (`fig5_impacts`); the cost terms are in Fig. 3b.
- New sweep of the payment received for LFP packs at the cost optimum (`job_lfp_fee`, `fee_lfp_sweep_k0.csv`).
- New runs of the cost optimum with the fixed costs of each technology at their bounds (`job_fixed_cost`, `fixed_cost_bounds_k0.csv`).
- New comparison of four normalisation references of f2 (`job_normalization`, `table_normalization_robustness.csv`).
- Flowsheets redrawn in black and white and grouped in two figures (Figs. A.1 and A.2 of the manuscript).
- Text only: the basis of three sensitivity ranges was corrected in `data/sensitivity_ranges.csv` (the ranges are
  unchanged), and some labels of the SM figures and flowsheets were reworded.

## Licences

- Code: MIT (`LICENSE`).
- Data compiled by the authors and generated results: CC BY 4.0 (`LICENSE-DATA.md`).
- Values derived from EverBatt 2023 remain subject to the EverBatt licence (BSD 3-Clause); see `NOTICE-EverBatt.md`.
  The EverBatt workbook is not redistributed.

## Citation

Please cite the article and this repository (`CITATION.cff`). All versions: https://doi.org/10.5281/zenodo.25458835
(this DOI always leads to the latest one, 1.2.0). Version 1.1.0: https://doi.org/10.5281/zenodo.25467511; version 1.0.0: https://doi.org/10.5281/zenodo.25458836.

## Contact

Pablo Bernal, LUT University and Universidad Católica del Norte, pablo.bernal@ce.ucn.cl
