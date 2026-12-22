# Data

All inputs of the model. Every parameter row carries its source; full references are in `references.csv`.
All costs are in USD of 2022 (EverBatt currency year); masses refer to end-of-life battery packs.

## `regions/<US|China|Korea>/`

One folder per EverBatt location preset ("EverBatt parameter set" in the paper). Plant data come from EverBatt 2023 runs
with a 4,000 t/yr plant and a 50/50 mass mix of NCM811 and LFP packs.

| File | Content | Units |
|---|---|---|
| `parameters.csv` | Scalar parameters: pack masses (`M_NCM`, `M_LFP`), transport rates (`CTC`, `CTP`), packaging (`C_pack`), fixed plant cost (`CF_Pyro`, `CF_Hydro` = ACC + FCOP), collection-centre cost (`CC`), capacity (`Q`), variable processing costs (`CR_<tech>_<chem>`), battery purchase price / gate fee (`Fee_<chem>`), currency year. Columns `source` and `refs` give the origin of each value | see `unit` column |
| `supply_packs_per_year.csv` | Packs available per collection centre and chemistry (ψ) | packs/yr |
| `composition_mass_fraction.csv` | Mass fraction of the 8 tracked materials in each pack (θ), EverBatt 2023 bill of materials | kg/kg pack |
| `recovery_NCM.csv`, `recovery_LFP.csv` | Overall recovery efficiency of each material by technology (η), EverBatt 2023 | – |
| `impacts_NCM.csv`, `impacts_LFP.csv` | Environmental factors per t of pack processed (λ), EverBatt 2023 output (water, CO2, GHG, energy, NOx, SOx; the model uses all except GHG) | per t pack |
| `product_prices.csv` | Selling price of recovered materials by technology, commercial form, source and price date | USD/kg |
| `collection_centres.csv` | Distance from each collection centre to each technology (DC) | km |
| `consumption_points.csv` | Distance from each technology to each consumption point (DP) | km |
| `variant_NCM622.csv`, `variant_NCM111.csv` | Parameters that change when the NCM grade is NCM622 or NCM111 (scenario analysis) | see `unit` |

Pyro = generic pyrometallurgical route of EverBatt; Hydro = EverBatt pre-processing + generic hydrometallurgical route.

## `everbatt2023/`

Raw outputs of the EverBatt 2023 runs used to build the tables above (see `tools/everbatt_extraction/`):
`everbatt2023_runs_raw.json` (costs, throughputs, bill of materials, product streams, emissions) and
`everbatt2023_cost_breakdown.json` (itemised variable, fixed and capital costs). Subject to the EverBatt licence
(`../NOTICE-EverBatt.md`).

## `sensitivity_ranges.csv`

Range of every factor of the sensitivity analysis, its type and its sources:

- `empirical`: techno-economic and environmental parameters (costs, prices, fees, recovery efficiencies, impact factors). Ranges are
  literature-based and are used in the Tornado and Morris analyses.
- `design`: structural parameters, which define the case study (supply volume, chemistry mix, distance scale). They are explored in
  scenario sweeps and are not mixed with the uncertainty analysis.

## `references.csv`

Key, full citation and DOI/URL of every source cited in the data files.
