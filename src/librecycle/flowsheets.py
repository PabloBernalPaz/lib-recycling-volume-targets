"""librecycle.flowsheets -- flowsheets of the four chemistry x technology combinations (SM).

Drawn by the authors from the process definitions of EverBatt 2023 (Dai et al., 2019): equipment sequence of the
'Preproc. Par.' and 'CM Rec Par.' sheets.
Flows (t/yr for a plant of 4,000 t of pack per year) come from the EverBatt 2023 runs in
data/everbatt2023/everbatt2023_runs_raw.json.
"""
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

from .model import RAW_JSON

plt.rcParams.update({'font.family': 'sans-serif', 'font.sans-serif': ['Arial', 'Liberation Sans', 'DejaVu Sans'],
                     'pdf.fonttype': 42, 'svg.fonttype': 'none'})
TEXT_W = 24.0 / 2.54   # in: drawn at the printed width of a landscape page of the SM (24 cm), all text >= 7 pt
FS = 7
_CACHE = {}


def _R():
    if 'R' not in _CACHE:
        _CACHE['R'] = json.load(open(RAW_JSON, encoding='utf-8'))
    return _CACHE['R']


def _label(chem):
    return chem.replace('NMC(', 'NCM').replace(')', '')


BLUE, GREEN, ORANGE, MAG, LINE = '#1ba1e2', '#339933', '#f0960e', '#d80073', '#1ba1e2'
BASE_T = 4000  # t of pack per year (plant capacity)
W_, H_ = 1.6, 0.8    # equipment box
PW, PH = 1.75, 0.72  # product pill


def box(ax, x, y, t):
    ax.add_patch(FancyBboxPatch((x - W_ / 2, y - H_ / 2), W_, H_, boxstyle='square,pad=0', fc=BLUE, ec='none'))
    ax.text(x, y, t, ha='center', va='center', color='white', fontsize=FS, linespacing=1.05)


def pill(ax, x, y, t, color, w=PW):
    ax.add_patch(FancyBboxPatch((x - w / 2, y - PH / 2), w, PH, boxstyle=f'round,pad=0,rounding_size={PH/2}', fc=color, ec='none'))
    ax.text(x, y, t, ha='center', va='center', color='white', fontsize=FS, linespacing=1.05)


def arrow(ax, p, q, color=LINE, via=None):
    pts = [p] + (via or []) + [q]
    for a, b in zip(pts[:-2], pts[1:-1]):
        ax.plot([a[0], b[0]], [a[1], b[1]], color=color, lw=0.8)
    ax.annotate('', xy=pts[-1], xytext=pts[-2], arrowprops=dict(arrowstyle='-|>', color=color, lw=0.8, mutation_scale=7))


def kg(v):
    return f'{BASE_T * v:,.0f} t'


def pyro(chem):
    d = _R()[f'single|{chem}|U.S.']
    lab = _label(chem)
    pr = d['prod_pyro']
    fp = d['feed_pack']
    lfp = fp.get('LFP', 0) > 0
    gas = 1 - sum(pr[k] for k in ('Copper metal', 'Co2+ in product', 'Ni2+ in product', 'Flue Dust', 'Slag'))
    fig, ax = plt.subplots(figsize=(TEXT_W, 4.6))
    y1, y2 = 4.0, 1.6
    xs = [1.2, 3.1, 5.0, 6.9, 8.8, 10.7]
    pill(ax, -0.8, y1, f'EoL {lab}\nLIB-pack\n{BASE_T:,} t/yr', MAG, w=1.6)
    for x, t in zip(xs[:5], ['Feed\nhopper', 'Feed\nconveyor', 'Smelter', 'Conveyor', 'Granulator']):
        box(ax, x, y1, t)
    arrow(ax, (0.0, y1), (xs[0] - W_ / 2, y1))
    for a, b in zip(xs[:4], xs[1:5]):
        arrow(ax, (a + W_ / 2, y1), (b - W_ / 2, y1))
    box(ax, xs[2], 5.6, 'Gas\ntreatment')
    arrow(ax, (xs[2], y1 + H_ / 2), (xs[2], 5.6 - H_ / 2))
    pill(ax, xs[4], 5.6, f'Exhaust gas (organics, electrolyte,\ngraphite) ~{kg(gas)}; flue dust {kg(pr["Flue Dust"])}', ORANGE, w=3.6)
    arrow(ax, (xs[2] + W_ / 2, 5.6), (xs[4] - 1.8, 5.6), ORANGE)
    slag = 'Slag ' + kg(pr['Slag']) + ('\n(Al, Fe, P, Li, steel)' if lfp else '\n(Al, Li, Mn, steel)')
    pill(ax, xs[2], 2.75, slag, ORANGE, w=2.2)
    arrow(ax, (xs[2], y1 - H_ / 2), (xs[2], 2.75 + PH / 2), ORANGE)
    # hydrometallurgical refining of the matte
    ax.text(xs[5] + 0.1, 3.0, 'Matte\n(Co, Cu, Ni)' if not lfp else 'Matte\n(Cu)', color=BLUE, fontsize=FS, ha='left')
    xl = [10.7, 8.8, 6.9, 5.0, 3.1]
    for x, t in zip(xl, ['Leaching\ntank', 'Solvent\nextraction', 'Electro-\nwinning', 'Solvent\nextraction', 'Solvent\nextraction']):
        box(ax, x, y2, t)
    arrow(ax, (xs[4] + W_ / 2, y1), (xl[0], y2 + H_ / 2), via=[(xs[5], y1), (xs[5], 2.6), (xl[0], 2.6)])
    for a, b in zip(xl[:-1], xl[1:]):
        arrow(ax, (a - W_ / 2, y2), (b + W_ / 2, y2))
    pill(ax, xl[2], 0.2, f'Cu metal\n{kg(pr["Copper metal"])}', GREEN, w=1.6)
    arrow(ax, (xl[2], y2 - H_ / 2), (xl[2], 0.2 + PH / 2), GREEN)
    if not lfp:
        pill(ax, xl[3], 0.2, f'Co$^{{2+}}$ product\n{kg(pr["Co2+ in product"])}', GREEN, w=1.6)
        pill(ax, xl[4], 0.2, f'Ni$^{{2+}}$ product\n{kg(pr["Ni2+ in product"])}', GREEN, w=1.6)
        arrow(ax, (xl[3], y2 - H_ / 2), (xl[3], 0.2 + PH / 2), GREEN)
        arrow(ax, (xl[4], y2 - H_ / 2), (xl[4], 0.2 + PH / 2), GREEN)
    box(ax, 1.2, y2, 'Water\ntreatment')
    arrow(ax, (xl[4] - W_ / 2, y2), (1.2 + W_ / 2, y2))
    pill(ax, -0.8, y2, f'Wastewater\n{BASE_T * pr["Waste(water)"]:,.0f} t', ORANGE, w=1.6)
    arrow(ax, (1.2 - W_ / 2, y2), (0.0, y2), ORANGE)
    ax.set_xlim(-1.8, 12.4); ax.set_ylim(-0.4, 6.3); ax.axis('off')
    ax.set_title(f'Pyrometallurgical recycling of {lab} LIB-packs (EverBatt 2023 generic Pyro process)\n'
                 'Flows in t per year for a plant of 4,000 t of LIB-pack per year', fontsize=8, loc='left')
    return fig


def hydro(chem):
    d = _R()[f'single|{chem}|U.S.']
    lab = _label(chem)
    pre, cm = d['prod_pre'], d['prod_hydro']
    lfp = d['feed_pack'].get('LFP', 0) > 0
    bm = pre['Black mass']
    gas = 1 - sum(pre.values())
    fig, ax = plt.subplots(figsize=(TEXT_W, 5.6))
    yA, yB = 6.0, 3.4
    xa = [1.2, 3.1, 5.0, 6.9, 8.8, 10.7]
    pill(ax, -0.8, yA, f'EoL {lab}\nLIB-pack\n{BASE_T:,} t/yr', MAG, w=1.6)
    for x, t in zip(xa, ['Hopper +\nconveyor', 'Crusher', 'Vibrating\nscreen', 'Heat\ntreatment\nfurnace', 'Cyclone +\neddy-current\nseparator', 'Air\nclassifier']):
        box(ax, x, yA, t)
    arrow(ax, (0.0, yA), (xa[0] - W_ / 2, yA))
    for a, b in zip(xa[:-1], xa[1:]):
        arrow(ax, (a + W_ / 2, yA), (b - W_ / 2, yA))
    box(ax, xa[3], 7.5, 'Gas\ntreatment')
    arrow(ax, (xa[3], yA + H_ / 2), (xa[3], 7.5 - H_ / 2), ORANGE)
    pill(ax, xa[5], 7.5, f'Exhaust gas (plastics,\nelectrolyte, binders) ~{kg(gas)}', ORANGE, w=3.0)
    arrow(ax, (xa[3] + W_ / 2, 7.5), (xa[5] - 1.5, 7.5), ORANGE)
    pill(ax, xa[4], 4.85, f'Al {kg(pre["Aluminum"])}  Cu {kg(pre["Copper"])}\nSteel {kg(pre["Steel"])}', GREEN, w=2.6)
    arrow(ax, (xa[4], yA - H_ / 2), (xa[4], 4.85 + PH / 2), GREEN)
    ax.text(xa[5] + 0.85, 4.75, f'Black mass\n{kg(bm)}', color=BLUE, fontsize=FS, ha='left')
    xb = [10.7, 8.8, 6.9, 5.0, 3.1, 1.2]
    for x, t in zip(xb, ['Leaching +\nmixing\ntanks', 'Filter\npress', 'Solvent\nextraction\n(x3)', 'Evaporator', 'Precipi-\ntation tank', 'Centrifuge\n+ dryer']):
        box(ax, x, yB, t)
    arrow(ax, (xa[5], yA - H_ / 2), (xb[0], yB + H_ / 2))
    for a, b in zip(xb[:-1], xb[1:]):
        arrow(ax, (a - W_ / 2, yB), (b + W_ / 2, yB))
    pill(ax, xb[1], 1.75, f'Graphite\n{kg(bm * cm["Graphite"])}', GREEN, w=1.6)
    arrow(ax, (xb[1], yB - H_ / 2), (xb[1], 1.75 + PH / 2), GREEN)
    if lfp:
        pill(ax, xb[2], 0.55, f'Solid waste {kg(bm * cm["Waste(solid)"])}\n(incl. Fe and P of LiFePO$_4$)', ORANGE, w=2.6)
        arrow(ax, (xb[1] - 0.3, yB - H_ / 2), (xb[2], 0.55 + PH / 2), ORANGE, via=[(xb[1] - 0.3, 2.6), (xb[2], 2.6)])
    else:
        co = sum(cm.get(k, 0) for k in ('Co2+ in product', 'Ni2+ in product', 'Mn2+ in product'))
        pill(ax, xb[2], 1.75, f'Co/Ni/Mn\ncompounds\n{kg(bm * co)}', GREEN, w=1.85)
        arrow(ax, (xb[2], yB - H_ / 2), (xb[2], 1.75 + PH / 2), GREEN)
        pill(ax, xb[3], 0.55, f'Solid waste {kg(bm * cm["Waste(solid)"])}', ORANGE, w=2.2)
        arrow(ax, (xb[1] - 0.3, yB - H_ / 2), (xb[3], 0.55 + PH / 2), ORANGE, via=[(xb[1] - 0.3, 2.4), (xb[3], 2.4)])
    pill(ax, xb[5], 1.75, f'Crude Li$_2$CO$_3$\n{kg(bm * cm["Lithium Carbonate (crude)"])}', GREEN, w=1.9)
    arrow(ax, (xb[5], yB - H_ / 2), (xb[5], 1.75 + PH / 2), GREEN)
    box(ax, 12.6, 1.75, 'Water\ntreatment')
    arrow(ax, (xb[0], yB - H_ / 2), (12.6, 1.75 + H_ / 2), ORANGE, via=[(xb[0], 2.6), (12.6, 2.6)])
    pill(ax, 12.6, 0.55, f'Wastewater\n{BASE_T * bm * cm["Waste(water)"]:,.0f} t', ORANGE, w=1.6)
    arrow(ax, (12.6, 1.75 - H_ / 2), (12.6, 0.55 + PH / 2), ORANGE)
    ax.text(-1.7, 6.75, 'Pre-treatment', fontsize=FS, color='#555', fontweight='bold')
    ax.text(-1.7, 4.15, 'Hydrometallurgical recovery', fontsize=FS, color='#555', fontweight='bold')
    ax.set_xlim(-1.8, 13.6); ax.set_ylim(0.0, 8.2); ax.axis('off')
    ax.set_title(f'Hydrometallurgical recycling of {lab} LIB-packs (EverBatt 2023 pre-treatment + generic Hydro process)\n'
                 'Flows in t per year for a plant of 4,000 t of LIB-pack per year', fontsize=8, loc='left')
    return fig



def make_flowsheets(results_dir):
    """Write the four flowsheets (PDF and SVG) to results_dir/figures_SM."""
    out = Path(results_dir) / 'figures_SM'
    out.mkdir(parents=True, exist_ok=True)
    note = ('Drawn by the authors based on the process definitions in EverBatt 2023 (Dai et al., 2019); '
            'flows from EverBatt 2023.\nGreen: products; orange: wastes; magenta: feed.')
    for chem in ['NMC(811)', 'LFP']:
        for tech, fn in (('pyro', pyro), ('hydro', hydro)):
            fig = fn(chem)
            fig.text(0.01, -0.02, note, fontsize=7, color='#555', va='top')
            name = f'flowsheet_{tech}_{_label(chem)}_4000t'
            for ext in ('pdf', 'svg'):
                fig.savefig(out / f'{name}.{ext}', bbox_inches='tight')
            plt.close(fig)
            print('saved', out / name, '(pdf, svg)')
