"""librecycle.flowsheets -- flowsheets of the four chemistry x technology combinations (Appendix A).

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
TEXT_W = 16.59 / 2.54   # in: drawn at the text width of the manuscript (16.59 cm), so all text prints at 7 pt
FS = 7
_CACHE = {}


def _R():
    if 'R' not in _CACHE:
        _CACHE['R'] = json.load(open(RAW_JSON, encoding='utf-8'))
    return _CACHE['R']


def _label(chem):
    return chem.replace('NMC(', 'NCM').replace(')', '')


# Black and white: node types differ by shape, outline and fill
INK, GREY = 'black', 'black'
UNIT, PROD, WASTE, FEED = 'unit', 'product', 'waste', 'feed'
STYLE = {UNIT: dict(fc='white', ec=GREY, lw=0.8, ls='-'), FEED: dict(fc='black', ec=INK, lw=0.8, ls='-'),
         PROD: dict(fc='white', ec=INK, lw=2.0, ls='-'), WASTE: dict(fc='white', ec=GREY, lw=0.8, ls=(0, (3, 2)))}
LINE = UNIT
BASE_T = 4000  # t of pack per year (plant capacity)
W_, H_ = 1.6, 0.8    # equipment box
PW, PH = 1.75, 0.72  # product pill


def box(ax, x, y, t):
    ax.add_patch(FancyBboxPatch((x - W_ / 2, y - H_ / 2), W_, H_, boxstyle='square,pad=0', **STYLE[UNIT]))
    ax.text(x, y, t, ha='center', va='center', color=INK, fontsize=FS, linespacing=1.05)


def pill(ax, x, y, t, kind, w=PW):
    ax.add_patch(FancyBboxPatch((x - w / 2, y - PH / 2), w, PH, boxstyle=f'round,pad=0,rounding_size={PH/2}', **STYLE[kind]))
    ax.text(x, y, t, ha='center', va='center', color='white' if kind == FEED else INK, fontsize=FS, linespacing=1.05)


def arrow(ax, p, q, kind=LINE, via=None):
    color, ls = (GREY, STYLE[WASTE]['ls']) if kind == WASTE else (INK, '-')
    pts = [p] + (via or []) + [q]
    for a, b in zip(pts[:-2], pts[1:-1]):
        ax.plot([a[0], b[0]], [a[1], b[1]], color=color, lw=0.8, ls=ls)
    ax.annotate('', xy=pts[-1], xytext=pts[-2], arrowprops=dict(arrowstyle='-|>', color=color, lw=0.8, ls=ls, mutation_scale=7, shrinkA=0, shrinkB=0))


def kg(v):
    return f'{BASE_T * v:,.0f} t'


def pyro(chem, ax):
    d = _R()[f'single|{chem}|U.S.']
    lab = _label(chem)
    pr = d['prod_pyro']
    fp = d['feed_pack']
    lfp = fp.get('LFP', 0) > 0
    gas = 1 - sum(pr[k] for k in ('Copper metal', 'Co2+ in product', 'Ni2+ in product', 'Flue Dust', 'Slag'))
    y1, y2 = 4.0, 1.6
    xs = [1.2, 3.1, 5.0, 6.9, 8.8, 10.7]
    pill(ax, -0.8, y1, f'EoL-LIBs\n({lab})\n{BASE_T:,} t/yr', FEED, w=1.6)
    for x, t in zip(xs[:5], ['Feed\nhopper', 'Feed\nconveyor', 'Smelter', 'Conveyor', 'Granulator']):
        box(ax, x, y1, t)
    arrow(ax, (0.0, y1), (xs[0] - W_ / 2, y1))
    for a, b in zip(xs[:4], xs[1:5]):
        arrow(ax, (a + W_ / 2, y1), (b - W_ / 2, y1))
    box(ax, xs[2], 5.6, 'Gas\ntreatment')
    arrow(ax, (xs[2], y1 + H_ / 2), (xs[2], 5.6 - H_ / 2))
    pill(ax, xs[4], 5.6, f'Exhaust gas (organics, electrolyte,\ngraphite) ~{kg(gas)}; flue dust {kg(pr["Flue Dust"])}', WASTE, w=3.6)
    arrow(ax, (xs[2] + W_ / 2, 5.6), (xs[4] - 1.8, 5.6), WASTE)
    slag = 'Slag ' + kg(pr['Slag']) + ('\n(Al, Fe, P, Li, steel)' if lfp else '\n(Al, Li, Mn, steel)')
    pill(ax, xs[2], 2.75, slag, WASTE, w=2.2)
    arrow(ax, (xs[2], y1 - H_ / 2), (xs[2], 2.75 + PH / 2), WASTE)
    # hydrometallurgical refining of the matte
    ax.text(xs[5] + 0.1, 3.0, 'Matte\n(Co, Cu, Ni)' if not lfp else 'Matte\n(Cu)', color=INK, fontsize=FS, ha='left')
    xl = [10.7, 8.8, 6.9, 5.0, 3.1]
    for x, t in zip(xl, ['Leaching\ntank', 'Solvent\nextraction', 'Electro-\nwinning', 'Solvent\nextraction', 'Solvent\nextraction']):
        box(ax, x, y2, t)
    arrow(ax, (xs[4] + W_ / 2, y1), (xl[0], y2 + H_ / 2), via=[(xs[5], y1), (xs[5], 2.6), (xl[0], 2.6)])
    for a, b in zip(xl[:-1], xl[1:]):
        arrow(ax, (a - W_ / 2, y2), (b + W_ / 2, y2))
    pill(ax, xl[2], 0.2, f'Cu metal\n{kg(pr["Copper metal"])}', PROD, w=1.6)
    arrow(ax, (xl[2], y2 - H_ / 2), (xl[2], 0.2 + PH / 2), PROD)
    if not lfp:
        pill(ax, xl[3], 0.2, f'Co$^{{2+}}$ product\n{kg(pr["Co2+ in product"])}', PROD, w=1.6)
        pill(ax, xl[4], 0.2, f'Ni$^{{2+}}$ product\n{kg(pr["Ni2+ in product"])}', PROD, w=1.6)
        arrow(ax, (xl[3], y2 - H_ / 2), (xl[3], 0.2 + PH / 2), PROD)
        arrow(ax, (xl[4], y2 - H_ / 2), (xl[4], 0.2 + PH / 2), PROD)
    box(ax, 1.2, y2, 'Water\ntreatment')
    arrow(ax, (xl[4] - W_ / 2, y2), (1.2 + W_ / 2, y2))
    pill(ax, -0.8, y2, f'Wastewater\n{BASE_T * pr["Waste(water)"]:,.0f} t', WASTE, w=1.6)
    arrow(ax, (1.2 - W_ / 2, y2), (0.0, y2), WASTE)


def hydro(chem, ax):
    d = _R()[f'single|{chem}|U.S.']
    lab = _label(chem)
    pre, cm = d['prod_pre'], d['prod_hydro']
    lfp = d['feed_pack'].get('LFP', 0) > 0
    bm = pre['Black mass']
    gas = 1 - sum(pre.values())
    yA, yB = 6.0, 3.4
    xa = [1.2, 3.1, 5.0, 6.9, 8.8, 10.7]
    pill(ax, -0.8, yA, f'EoL-LIBs\n({lab})\n{BASE_T:,} t/yr', FEED, w=1.6)
    for x, t in zip(xa, ['Hopper +\nconveyor', 'Crusher', 'Vibrating\nscreen', 'Heat\ntreatment\nfurnace', 'Cyclone +\neddy-current\nseparator', 'Air\nclassifier']):
        box(ax, x, yA, t)
    arrow(ax, (0.0, yA), (xa[0] - W_ / 2, yA))
    for a, b in zip(xa[:-1], xa[1:]):
        arrow(ax, (a + W_ / 2, yA), (b - W_ / 2, yA))
    box(ax, xa[3], 7.5, 'Gas\ntreatment')
    arrow(ax, (xa[3], yA + H_ / 2), (xa[3], 7.5 - H_ / 2), WASTE)
    pill(ax, xa[5], 7.5, f'Exhaust gas (plastics,\nelectrolyte, binders) ~{kg(gas)}', WASTE, w=3.0)
    arrow(ax, (xa[3] + W_ / 2, 7.5), (xa[5] - 1.5, 7.5), WASTE)
    pill(ax, xa[4], 4.85, f'Al {kg(pre["Aluminum"])}  Cu {kg(pre["Copper"])}\nSteel {kg(pre["Steel"])}', PROD, w=2.6)
    arrow(ax, (xa[4], yA - H_ / 2), (xa[4], 4.85 + PH / 2), PROD)
    ax.text(xa[5] + 0.85, 4.75, f'Black mass\n{kg(bm)}', color=INK, fontsize=FS, ha='left')
    xb = [10.7, 8.8, 6.9, 5.0, 3.1, 1.2]
    for x, t in zip(xb, ['Leaching +\nmixing\ntanks', 'Filter\npress', 'Solvent\nextraction\n(x3)', 'Evaporator', 'Precipi-\ntation tank', 'Centrifuge\n+ dryer']):
        box(ax, x, yB, t)
    arrow(ax, (xa[5], yA - H_ / 2), (xb[0], yB + H_ / 2))
    for a, b in zip(xb[:-1], xb[1:]):
        arrow(ax, (a - W_ / 2, yB), (b + W_ / 2, yB))
    pill(ax, xb[1], 1.75, f'Graphite\n{kg(bm * cm["Graphite"])}', PROD, w=1.6)
    arrow(ax, (xb[1], yB - H_ / 2), (xb[1], 1.75 + PH / 2), PROD)
    if lfp:
        pill(ax, xb[2], 0.55, f'Solid waste {kg(bm * cm["Waste(solid)"])}\n(incl. Fe and P of LiFePO$_4$)', WASTE, w=3.1)
        arrow(ax, (xb[1] - 0.3, yB - H_ / 2), (xb[2], 0.55 + PH / 2), WASTE, via=[(xb[1] - 0.3, 2.6), (xb[2], 2.6)])
    else:
        co = sum(cm.get(k, 0) for k in ('Co2+ in product', 'Ni2+ in product', 'Mn2+ in product'))
        pill(ax, xb[2], 1.75, f'Co/Ni/Mn\ncompounds\n{kg(bm * co)}', PROD, w=1.85)
        arrow(ax, (xb[2], yB - H_ / 2), (xb[2], 1.75 + PH / 2), PROD)
        pill(ax, xb[3], 0.55, f'Solid waste {kg(bm * cm["Waste(solid)"])}', WASTE, w=2.2)
        arrow(ax, (xb[1] - 0.3, yB - H_ / 2), (xb[3], 0.55 + PH / 2), WASTE, via=[(xb[1] - 0.3, 2.4), (xb[3], 2.4)])
    pill(ax, xb[5], 1.75, f'Crude Li$_2$CO$_3$\n{kg(bm * cm["Lithium Carbonate (crude)"])}', PROD, w=1.9)
    arrow(ax, (xb[5], yB - H_ / 2), (xb[5], 1.75 + PH / 2), PROD)
    box(ax, 12.6, 1.75, 'Water\ntreatment')
    arrow(ax, (xb[0], yB - H_ / 2), (12.6, 1.75 + H_ / 2), WASTE, via=[(xb[0], 2.6), (12.6, 2.6)])
    pill(ax, 12.6, 0.55, f'Wastewater\n{BASE_T * bm * cm["Waste(water)"]:,.0f} t', WASTE, w=1.6)
    arrow(ax, (12.6, 1.75 - H_ / 2), (12.6, 0.55 + PH / 2), WASTE)
    ax.text(-1.6, 6.75, 'Pre-treatment', fontsize=FS, color='black', fontweight='bold')
    ax.text(-1.6, 4.15, 'Recovery plant', fontsize=FS, color='black', fontweight='bold')


XLIM = {pyro: (-1.62, 12.45), hydro: (-1.62, 13.42)}
YLIM = {pyro: (-0.2, 6.6), hydro: (0.15, 8.4)}


def make_flowsheets(results_dir):
    """Write Figs. A.1 (Pyro) and A.2 (Hydro), each with (a) NCM811 and (b) LFP, to results_dir/figures_paper."""
    out = Path(results_dir) / 'figures_paper'
    out.mkdir(parents=True, exist_ok=True)
    for n, (tech, fn) in enumerate((('pyro', pyro), ('hydro', hydro)), 1):
        x, y = XLIM[fn], YLIM[fn]
        h = TEXT_W * (y[1] - y[0]) / (x[1] - x[0]) * 1.06
        fig = plt.figure(figsize=(TEXT_W, 2 * h))
        for i, chem in enumerate(['NMC(811)', 'LFP']):
            ax = fig.add_axes([0, 0.5 * (1 - i), 1, 0.5])
            fn(chem, ax)
            ax.set_xlim(*x); ax.set_ylim(*y); ax.axis('off')
            ax.text(x[0], y[1] - 0.05, f'({"ab"[i]}) {_label(chem)}', fontsize=9, fontweight='bold', ha='left', va='top')
        name = f'figA{n}_flowsheets_{tech}'
        for ext in ('pdf', 'svg'):
            fig.savefig(out / f'{name}.{ext}')
        plt.close(fig)
        print('saved', name, '(pdf, svg)')
