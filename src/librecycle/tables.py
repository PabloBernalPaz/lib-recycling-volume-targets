"""librecycle.tables -- Tables 2 and 3 of the manuscript, built from data/ and the results CSVs.

Table 2  techno-economic parameters by EverBatt parameter set, with sensitivity range and source
Table 3  pack inventory by element, recovery efficiency by chemistry and technology, EU 2023/1542
         material-recovery targets, and value of material recovered / not recovered per tonne of pack
Both are written as CSV and as a LaTeX (booktabs) body in results/tables_paper/.
"""
from pathlib import Path

import numpy as np
import pandas as pd

from . import model as W

EU_TARGETS = {'Co': (90, 95), 'Ni': (90, 95), 'Cu': (90, 95), 'Li': (50, 80)}   # Regulation (EU) 2023/1542, Annex XII Part C


def _range_txt(r):
    lo, hi = r['low'], r['high']
    if r['factor'].startswith('Fee_NCM'):
        return f'{lo:g} to {hi:g}x'
    return f'x{lo:g}-{hi:g}'


def table2(results_dir):
    D = Path(results_dir)
    data = D.parent / 'data'
    cp = pd.read_csv(D / 'table_cost_parameters.csv')
    rng = pd.read_csv(data / 'sensitivity_ranges.csv').set_index('factor')
    prm = {p: pd.read_csv(data / 'regions' / p / 'parameters.csv').set_index('parameter')['value'] for p in W.PRESETS}

    def cpv(p, tech, item, col):
        r = cp[(cp.preset == p) & (cp.tech == tech) & cp['item'].str.startswith(item)]
        return float(r[col].iloc[0])

    rows = []

    def add(name, unit, vals, fmt, factor=None, source=''):
        rng_txt, rng_ref = '', ''
        if factor is not None and factor in rng.index:
            rng_txt = _range_txt(rng.loc[factor].to_dict() | {'factor': factor})
            rng_ref = rng.loc[factor, 'refs']
        rows.append(dict(parameter=name, unit=unit, **{p: fmt.format(v) for p, v in zip(W.PRESETS, vals)},
                         sensitivity_range=rng_txt, range_refs=rng_ref if isinstance(rng_ref, str) else '', base_source=source))

    for tech in ('Pyro', 'Hydro'):
        add(f'Annualized capital cost, ACC ({tech})', 'MM USD/yr',
            [cpv(p, tech, 'ACC', 'USD_per_yr') / 1e6 for p in W.PRESETS], '{:.2f}', f'ACC_{tech}', 'dai2019everbatt')
    for tech in ('Pyro', 'Hydro'):
        add(f'Fixed operating cost, FCOP ({tech})', 'MM USD/yr',
            [cpv(p, tech, 'FCOP', 'USD_per_yr') / 1e6 for p in W.PRESETS], '{:.2f}', f'FCOP_{tech}', 'dai2019everbatt')
    for chem in ('NCM', 'LFP'):
        for tech in ('Pyro', 'Hydro'):
            add(f'Variable processing cost, C_aj ({chem}, {tech})', 'USD/t',
                [cpv(p, tech, f'C_R {chem}', 'USD_per_t') for p in W.PRESETS], '{:,.0f}', f'CR_{tech}', 'dai2019everbatt')
    for chem in ('NCM', 'LFP'):
        add(f'Battery purchase price (+) / gate fee (-), {chem}', 'USD/t',
            [float(prm[p][f'Fee_{chem}']) for p in W.PRESETS], '{:+,.0f}', f'Fee_{chem}', 'dai2019everbatt')
    add('Hazardous-goods packaging', 'USD/t', [float(prm[p]['C_pack']) for p in W.PRESETS], '{:,.0f}', None, 'dai2019everbatt')
    add('Collection-centre cost, C_i', 'USD/yr', [float(prm[p]['CC']) for p in W.PRESETS], '{:,.0f}', 'CC',
        'rosenberg2023dynamic; dai2019everbatt')
    add('Transport rate CC-RP / RP-CP', 'USD/(t km)',
        [f"{float(prm[p]['CTC']):.3f} / {float(prm[p]['CTP']):.3f}" for p in W.PRESETS], '{}', None, 'dai2019everbatt')
    add('Plant capacity, Q_j', 't/yr', [float(prm[p]['Q']) for p in W.PRESETS], '{:,.0f}', None,
        'rosenberg2023dynamic; dai2019everbatt')
    add('LIB-pack mass, M_a (NCM811 / LFP)', 't/LIB-pack',
        [f"{float(prm[p]['M_NCM']):.3f} / {float(prm[p]['M_LFP']):.3f}" for p in W.PRESETS], '{}', None, 'dai2019everbatt')
    add('Recovery efficiency, eta', '-', ['Table 3'] * 3, '{}', 'eta_Pyro', 'dai2019everbatt')
    add('Material prices, P_k', 'USD/kg', ['by material'] * 3, '{}', 'P_Li', 'see product_prices.csv')
    add('Impact factors, lambda', 'per t', ['by chemistry and technology'] * 3, '{}', 'lambda_Pyro', 'dai2019everbatt')
    return pd.DataFrame(rows)


def table3(results_dir):
    D = Path(results_dir)
    eb = pd.read_csv(D / 'table_element_balance.csv')
    eb = eb[eb.preset == W.PRESETS[0]]                     # bill of materials and recovery are the same in the 3 sets
    av = pd.read_csv(D / 'table_material_left_available.csv')
    val = pd.read_csv(D / 'table_value_recovered_vs_available.csv').set_index(['chem', 'tech'])
    fepo4 = float(av[(av.chem == 'LFP') & (av['item'] == 'FePO4')].content_kg_t.iloc[0])

    def get(chem, tech, mat, col):
        r = eb[(eb.chem == chem) & (eb.tech == tech) & (eb.material == mat)]
        return float(r[col].iloc[0]) if len(r) else np.nan

    MATS = [('Li', 'Li'), ('Co', 'Co'), ('Ni', 'Ni'), ('Mn', 'Mn'), ('FePO4', 'FePO4 (Fe, P, O of LiFePO4)'), ('Cu', 'Cu'),
            ('Al', 'Al'), ('Steel', 'Steel'), ('Graphite', 'Graphite'), ('Other (outside tracked inventory)', 'Other')]
    rows = []
    for key, name in MATS:
        r = dict(material=name)
        for chem in ('NCM', 'LFP'):
            if key == 'FePO4':
                c = fepo4 if chem == 'LFP' else 0.0
            elif key.startswith('Other') and chem == 'LFP':
                c = get(chem, 'Hydro', key, 'content_kg_per_t') - fepo4
            else:
                c = get(chem, 'Hydro', key, 'content_kg_per_t')
            r[f'content_{chem}_kg_t'] = c if c and c > 1e-9 else np.nan
            for tech in ('Pyro', 'Hydro'):
                eta = 0.0 if key in ('FePO4',) or key.startswith('Other') else get(chem, tech, key, 'recovery')
                r[f'eta_{chem}_{tech}_pct'] = np.nan if (not c or np.isnan(c) or c < 1e-9) else 100 * eta
        t = EU_TARGETS.get(key)
        r['EU_2027_pct'], r['EU_2031_pct'] = (t if t else (np.nan, np.nan))
        rows.append(r)
    for lab, col in [('Value recovered (USD/t pack)', 'value_recovered_USD_t'),
                     ('Value not recovered (USD/t pack)', 'value_available_USD_t'),
                     ('Share of value not recovered (%)', 'share_value_left')]:
        r = dict(material=lab)
        for chem, vk in (('NCM', 'NCM811'), ('LFP', 'LFP')):
            for tech in ('Pyro', 'Hydro'):
                v = float(val.loc[(vk, tech), col])
                r[f'eta_{chem}_{tech}_pct'] = 100 * v if col == 'share_value_left' else v
        rows.append(r)
    return pd.DataFrame(rows)


def _tex(df, cols, heads, fmts):
    lines = [' & '.join(heads) + r' \\', r'\midrule']
    for _, r in df.iterrows():
        cells = []
        for c, f in zip(cols, fmts):
            v = r.get(c, '')
            if isinstance(v, float) and np.isnan(v):
                cells.append('--')
            elif f and isinstance(v, (int, float, np.floating)):
                cells.append(f.format(v))
            else:
                cells.append(str(v).replace('_', r'\_').replace('%', r'\%'))
        lines.append(' & '.join(cells) + r' \\')
    return '\n'.join(lines)


def make_paper_tables(results_dir):
    """Write Tables 2 and 3 (CSV + LaTeX body) to results_dir/tables_paper/ and return them."""
    D = Path(results_dir)
    out = D / 'tables_paper'
    out.mkdir(parents=True, exist_ok=True)
    t2, t3 = table2(D), table3(D)
    t2.to_csv(out / 'table2_parameters.csv', index=False)
    t3.to_csv(out / 'table3_inventory_recovery.csv', index=False)
    (out / 'table2_parameters_body.tex').write_text(_tex(
        t2, ['parameter', 'unit', *W.PRESETS, 'sensitivity_range', 'range_refs'],
        ['Parameter', 'Unit', *W.PRESETS, 'Sensitivity range', 'Source of range'], [None] * 7), encoding='utf-8')
    cols = ['material', 'content_NCM_kg_t', 'content_LFP_kg_t', 'eta_NCM_Pyro_pct', 'eta_NCM_Hydro_pct',
            'eta_LFP_Pyro_pct', 'eta_LFP_Hydro_pct', 'EU_2027_pct', 'EU_2031_pct']
    (out / 'table3_inventory_recovery_body.tex').write_text(_tex(
        t3, cols, ['Material', 'NCM811', 'LFP', 'NCM Pyro', 'NCM Hydro', 'LFP Pyro', 'LFP Hydro', 'EU 2027', 'EU 2031'],
        [None, '{:.1f}', '{:.1f}', '{:,.0f}', '{:,.0f}', '{:,.0f}', '{:,.0f}', '{:.0f}', '{:.0f}']), encoding='utf-8')
    print('saved', out / 'table2_parameters.csv', '|', out / 'table3_inventory_recovery.csv')
    return t2, t3
