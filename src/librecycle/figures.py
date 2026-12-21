"""librecycle.figures -- figures of the manuscript (Figs. 2-5) and of the Supplementary Material.

Fig 2  Pareto fronts with Eq. (5) as (a) '=' and (b) '>=' (same axes), and technology configuration per rho
       for (c) '=' and (d) '>='
Fig 3  the three technology configurations at rho = 0.7 (Hydro k = 0, Pyro k = 9, both k = 10):
       (a) network, (b) cost decomposition and net f1 per regional parameter set,
       (c) value of material recovered and not recovered
Fig 4  (a) Tornado over empirical parameters (rho = 0.7, k = 1) + (b) Morris (mean over rho > 0)
Fig 5  (a) terms of f1 at rho = 0.3, 0.7, 1.0 and k = 0, 5, 10; (b) impacts per category vs rho at k = 0 and k = 10
SM     scenario sweeps over design parameters (supply volume, chemistry mix, distances)
Fig 1 (network schemes) is a drawing and is not generated here.
"""
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.patches import Circle, FancyBboxPatch

from . import model as W

_OUT = {'dir': Path('.')}
REGIONS = W.PRESETS
CAT = ['#2a78d6', '#eb6834', '#1baf7a']
REGION_COLOR = dict(zip(REGIONS, CAT))
TECH_COLOR = {'Hydro': CAT[0], 'Pyro': CAT[1], 'Both': CAT[2]}
SEQ = LinearSegmentedColormap.from_list('b', ['#cde2fb', '#9ec5f4', '#6da7ec', '#3987e5', '#256abf', '#184f95', '#0d366b'])
INK, MUTED = '#000000', '#6b6a66'
# Origin-like style, as in the figures of the submitted manuscript: closed frame, inward major and minor ticks
# on all four sides, Arial, black-edged legend boxes. Figures are written as vector files (PDF and SVG) with
# the text kept as text (TrueType embedded in the PDF).
plt.rcParams.update({
    'font.family': 'sans-serif', 'font.sans-serif': ['Arial', 'Liberation Sans', 'DejaVu Sans'],
    'font.size': 8, 'axes.titlesize': 8, 'axes.labelsize': 8, 'xtick.labelsize': 7, 'ytick.labelsize': 7,
    'legend.fontsize': 7, 'legend.title_fontsize': 7, 'axes.linewidth': 0.6, 'xtick.major.width': 0.6,
    'ytick.major.width': 0.6, 'xtick.minor.width': 0.4, 'ytick.minor.width': 0.4, 'xtick.major.size': 3,
    'ytick.major.size': 3, 'xtick.minor.size': 1.5, 'ytick.minor.size': 1.5, 'lines.linewidth': 1.0,
    'mathtext.fontset': 'stix', 'xtick.direction': 'in', 'ytick.direction': 'in',
    'xtick.top': True, 'ytick.right': True, 'xtick.minor.visible': True, 'ytick.minor.visible': True,
    'legend.frameon': True, 'legend.edgecolor': INK, 'legend.fancybox': False,
    'axes.formatter.use_mathtext': True, 'pdf.fonttype': 42, 'svg.fonttype': 'none',
})
VECTOR_FORMATS = ('pdf', 'svg')
TEXT_W = 16.0 / 2.54        # in: full text width of the manuscript; figures are drawn at their printed size
IMP_LAB = {'Water': 'Water (L)', 'CO2': r'CO$_2$ (kg)', 'Energy': 'Energy (MJ)', 'NOx': r'NO$_x$ (g)', 'SOx': r'SO$_x$ (g)'}
CFG = {'Hydro_only': 'Hydro', 'Pyro_only': 'Pyro', 'Both': 'Both'}



def save(fig, name):
    """Write the figure as PDF and SVG (vector) and close it."""
    stem = Path(name).stem
    for ext in VECTOR_FORMATS:
        fig.savefig(_OUT['dir'] / f'{stem}.{ext}', bbox_inches='tight')
    plt.close(fig)
    print('saved', _OUT['dir'] / stem, '(' + ', '.join(VECTOR_FORMATS) + ')')


def save_to(fig, folder, stem, close=True):
    """Write fig as PDF and SVG to folder (used by the notebook for SM figures)."""
    folder = Path(folder); folder.mkdir(parents=True, exist_ok=True)
    for ext in VECTOR_FORMATS:
        fig.savefig(folder / f'{stem}.{ext}', bbox_inches='tight')
    if close:
        plt.close(fig)
    print('saved', folder / stem, '(' + ', '.join(VECTOR_FORMATS) + ')')


def no_minor(ax, axis='x'):
    """Remove minor ticks from a categorical axis."""
    ax.tick_params(axis=axis, which='minor', bottom=False, top=False, left=False, right=False)


def panel_letter(fig, x, y, s):
    fig.text(x, y, s, fontsize=10, fontweight='bold')



CHEM_COLOR = {'NCM': '#2b2b2b', 'LFP': '#2b2b2b'}
CHEM_LS = {'NCM': '-', 'LFP': (0, (3, 2))}


def draw_network(ax, v, title):
    """Collection centres -> plants (Pyro top, Hydro bottom) -> consumption points, drawn on a square canvas.
    Arrows from the centres are coloured by chemistry; unused plants and consumption points are left white."""
    X = v[v.var_type == 'X']
    Zv = v[v.var_type == 'Z']
    I = sorted(X.idx_2.unique(), key=lambda s: int(s[1:]))
    L = sorted(Zv.idx_3.unique())
    flow = X.groupby(['idx_2', 'idx_3', 'idx_1']).value.sum()
    tech = X.groupby('idx_3').value.sum()
    zjl = Zv.groupby(['idx_2', 'idx_3']).value.sum()
    ax.set_xlim(0, 1); ax.set_ylim(0, 1); ax.set_aspect('equal'); ax.axis('off')
    R = 0.068
    xc, xp, xl = 0.10, 0.50, 0.90
    ys = np.linspace(0.90, 0.10, len(I))
    yj = {'Pyro': 0.67, 'Hydro': 0.33}
    yl = dict(zip(L, np.linspace(0.62, 0.38, len(L))))
    bw, bh = 0.26, 0.15
    arr = dict(arrowstyle='-|>', mutation_scale=7, shrinkA=0, shrinkB=0)
    for y, i in zip(ys, I):
        on = any(flow.get((i, j, a), 0) > 1e-3 for j in yj for a in CHEM_COLOR)
        ax.add_patch(Circle((xc, y), R, facecolor='#4393c3' if on else 'white', edgecolor=INK, lw=0.7, zorder=3))
        ax.text(xc, y, i, ha='center', va='center', fontsize=7, color='white' if on else INK, zorder=4)
        for j in yj:
            chems = [a for a in ('NCM', 'LFP') if flow.get((i, j, a), 0) > 1e-3]
            for n_, a in enumerate(chems):
                off = 0.018 * (n_ - (len(chems) - 1) / 2)
                ax.annotate('', xy=(xp - bw / 2, yj[j] + off), xytext=(xc + R, y + off),
                            arrowprops=dict(color=CHEM_COLOR[a], lw=0.8, ls=CHEM_LS[a], **arr), zorder=2)
    for j, y in yj.items():
        on = tech.get(j, 0) > 1e-3
        ax.add_patch(FancyBboxPatch((xp - bw / 2, y - bh / 2), bw, bh, boxstyle='round,pad=0.008',
                                    facecolor=TECH_COLOR[j] if on else 'white', edgecolor=INK if on else MUTED,
                                    lw=0.7, ls='-' if on else '--', zorder=3))
        ax.text(xp, y, j, ha='center', va='center', fontsize=7, fontweight='bold',
                color='white' if on else MUTED, zorder=4)
        for l in L:
            if zjl.get((j, l), 0) > 1e-3:
                ax.annotate('', xy=(xl - R, yl[l]), xytext=(xp + bw / 2, y),
                            arrowprops=dict(color='#8a8a8a', lw=0.9, **arr), zorder=2)
    for l, y in yl.items():
        on = any(zjl.get((j, l), 0) > 1e-3 for j in yj)
        ax.add_patch(Circle((xl, y), R, facecolor='#184f95' if on else 'white', edgecolor=INK, lw=0.7, zorder=3))
        ax.text(xl, y, l, ha='center', va='center', fontsize=7, color='white' if on else INK, zorder=4)
    ax.set_title(title, fontsize=8, pad=4)



def nondominated(s, tol=1e-6):
    """Distinct non-dominated points of one front, judged in the space that is optimized (f1, f2_local).
    The points kept are then plotted with the globally normalized f2 (f2_global), as in the manuscript."""
    s = s.sort_values(['f1', 'f2_local'])
    keep, best, last_f1 = [], np.inf, None
    for idx, r in s.iterrows():
        if r.f2_local < best - tol:
            keep.append(idx); best = r.f2_local
    return s.loc[keep]


def make_paper_figures(results_dir, mode='eq'):
    """Figures 2-5 of the manuscript from the CSV results in results_dir (written to results_dir/figures_paper)."""
    D = Path(results_dir)
    MODE = mode
    _OUT['dir'] = D / 'figures_paper'
    _OUT['dir'].mkdir(parents=True, exist_ok=True)
    par_all = pd.read_csv(D / 'pareto_base.csv', keep_default_na=False, na_values=[''])
    par = par_all[par_all['mode'] == MODE]
    vrs = pd.read_csv(D / 'vars_base.csv', keep_default_na=False, na_values=[''])
    vrs = vrs[vrs['mode'] == MODE]
    # Fig 2: (a, b) Pareto fronts with Eq. (5) as '=' and '>=', (c, d) technology configuration per rho
    rhos = sorted(r for r in par_all.rho.unique() if r > 0)
    norm = plt.Normalize(min(rhos), max(rhos))
    MODES = [('eq', 'Eq. (5) $=$'), ('geq', r'Eq. (5) $\geq$')]
    fig = plt.figure(figsize=(TEXT_W, 8.6))
    gs = fig.add_gridspec(4, 4, width_ratios=[1, 1, 1, 0.06], height_ratios=[1, 1, 0.8, 0.8], hspace=0.42, wspace=0.12)
    front_axes, share_axes = [], []
    for row_, (m_, mlab) in enumerate(MODES):
        axs = [fig.add_subplot(gs[row_, i]) for i in range(3)]
        for i, reg in enumerate(REGIONS):
            ax = axs[i]
            if front_axes:
                ax.sharex(front_axes[0][i]); ax.sharey(front_axes[0][0])
            elif i:
                ax.sharey(axs[0])
            if i:
                ax.tick_params(labelleft=False)
            dg = par_all[(par_all.preset == reg) & (par_all['mode'] == m_)]
            for r in rhos:
                s_ = nondominated(dg[np.isclose(dg.rho, r)])
                ax.plot(s_.f1, s_.f2_global, marker='o', ms=3, lw=1.2, color=SEQ(norm(r)))
            ax.set_title(f'{reg}, {mlab}'); ax.set_xlabel(r'$f_1$ (MM USD yr$^{-1}$)')
        axs[0].set_ylabel(r'$f_2$ (normalized)')
        cb = fig.colorbar(plt.cm.ScalarMappable(cmap=SEQ, norm=norm), cax=fig.add_subplot(gs[row_, 3]))
        cb.set_label(r'Recycling target, $\rho$')
        front_axes.append(axs)
    for row_, (m_, mlab) in enumerate(MODES):
        axs = [fig.add_subplot(gs[2 + row_, i]) for i in range(3)]
        for i, reg in enumerate(REGIONS):
            ax = axs[i]
            s_ = par_all[(par_all.preset == reg) & (par_all['mode'] == m_) & (par_all.rho > 0)]
            c = pd.crosstab(s_.rho, s_.tech_config.map(CFG), normalize='index').reindex(columns=['Hydro', 'Pyro', 'Both'], fill_value=0)
            if i:
                ax.sharey(axs[0]); ax.tick_params(labelleft=False)
            bb = np.zeros(len(c))
            for t_ in ['Hydro', 'Pyro', 'Both']:
                ax.bar(c.index.to_numpy(), c[t_], bottom=bb, color=TECH_COLOR[t_], width=0.07, label=t_)
                bb += c[t_].to_numpy()
            ax.set_ylim(0, 1); ax.set_title(f'{reg}, {mlab}'); ax.set_xlabel(r'Recycling target, $\rho$')
            ax.set_xticks([0.2, 0.4, 0.6, 0.8, 1.0]); ax.set_xlim(0.04, 1.06)
            ax.tick_params(axis='x', which='minor', bottom=False, top=False)
        axs[0].set_ylabel(f'Share of cost-cap steps\n($k=0,\\dots,{W.NUM_POINTS}$)')
        if row_ == 1:
            fig.legend(*axs[-1].get_legend_handles_labels(), title='Technology', loc='upper center', ncol=3,
                       bbox_to_anchor=(0.5, axs[-1].get_position().y0 - 0.045))
        share_axes.append(axs)
    for lt, ax_ in zip('abcd', [front_axes[0][0], front_axes[1][0], share_axes[0][0], share_axes[1][0]]):
        pos = ax_.get_position()
        panel_letter(fig, 0.0, pos.y1 + 0.012, f'({lt})')
    save(fig, 'fig2_tradeoff_technology')

    # Fig 3 (three configurations)
    RHO_NET = 0.7
    CFG_ORDER = [('Hydro_only', 'Hydro', min), ('Pyro_only', 'Pyro', max), ('Both', 'Both', min)]
    k_cfg = {}
    for reg in REGIONS:
        g = par[(par.preset == reg) & np.isclose(par.rho, RHO_NET)]
        for cfg, lab, pick in CFG_ORDER:
            ks = g[g.tech_config == cfg].k
            k_cfg[reg, lab] = int(pick(ks)) if len(ks) else None
    av = pd.read_csv(D / 'table_material_left_available.csv')
    av = av[av.chem.isin(['NCM811', 'LFP'])].assign(chem=lambda x: x.chem.replace({'NCM811': 'NCM'}))
    GROUP = {'Li': 'Li', 'Co': 'Co + Ni', 'Ni': 'Co + Ni', 'Mn': 'Mn', 'Cu': 'Cu', 'FePO4': r'FePO$_4$'}
    av['group'] = av['item'].map(GROUP).fillna('Al, steel, graphite, other')
    per_t = av.groupby(['chem', 'tech', 'group'])[['value_recovered_USD_t', 'value_available_USD_t']].sum()
    GRP = ['Co + Ni', 'Li', 'Cu', 'Mn', r'FePO$_4$', 'Al, steel, graphite, other']
    GCOL = dict(zip(GRP, ['#184f95', '#eb6834', '#b87333', '#8c6bb1', '#1baf7a', '#bdbdbd']))

    # material value of each configuration (MM USD/yr), per region
    def material_value(row):
        rec = {g_: 0.0 for g_ in GRP}; lost = {g_: 0.0 for g_ in GRP}
        for a in ('NCM', 'LFP'):
            for j in ('Pyro', 'Hydro'):
                t_ = row[f't_{a}_{j}']
                if t_ <= 0:
                    continue
                for g_ in GRP:
                    if (a, j, g_) in per_t.index:
                        rec[g_] += t_ * per_t.loc[(a, j, g_), 'value_recovered_USD_t'] / 1e6
                        lost[g_] += t_ * per_t.loc[(a, j, g_), 'value_available_USD_t'] / 1e6
        return rec, lost

    rows3 = {}
    for reg in REGIONS:
        for cfg, lab, _ in CFG_ORDER:
            k = k_cfg[reg, lab]
            if k is not None:
                rows3[reg, lab] = par[(par.preset == reg) & np.isclose(par.rho, RHO_NET) & (par.k == k)].iloc[0]
    val3 = {key: material_value(r) for key, r in rows3.items()}
    pd.DataFrame([dict(preset=reg, config=lab, k=int(r.k), f1=r.f1, f2=r.f2_global,
                       t_NCM=r.t_NCM_Pyro + r.t_NCM_Hydro, t_LFP=r.t_LFP_Pyro + r.t_LFP_Hydro,
                       **{f'rec_{g_}': val3[reg, lab][0][g_] for g_ in GRP}, **{f'lost_{g_}': val3[reg, lab][1][g_] for g_ in GRP})
                  for (reg, lab), r in rows3.items()]).to_csv(D / 'fig3_configurations_data.csv', index=False)
    # processed masses (and hence material value) are the same in the three parameter sets when only costs differ:
    # then one network row and one bar per configuration suffice, and f1 is reported per parameter set
    same = all(np.isclose(rows3[REGIONS[0], lab].t_NCM_Pyro + rows3[REGIONS[0], lab].t_NCM_Hydro,
                          rows3[reg, lab].t_NCM_Pyro + rows3[reg, lab].t_NCM_Hydro)
               and rows3[REGIONS[0], lab].tech_config == rows3[reg, lab].tech_config
               for reg in REGIONS for _, lab, _ in CFG_ORDER if (reg, lab) in rows3 and (REGIONS[0], lab) in rows3)
    net_regions = [REGIONS[0]] if same else REGIONS
    bar_regions = [REGIONS[0]] if same else REGIONS

    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch
    COST = [('fixed_ACC', ['fixed_ACC'], 'Capital (ACC)', '#92c5de'),
            ('fixed_FCOP', ['fixed_FCOP'], 'Fixed operating (FCOP)', '#4393c3'),
            ('processing_var', ['processing_var'], 'Variable processing', '#b2182b'),
            ('packaging', ['packaging'], 'Packaging', '#f4a582'),
            ('battery_fee', ['battery_fee'], 'Battery fee', '#d6604d'),
            ('other', ['trans_CC_RP', 'trans_RP_CP', 'fixed_CC'], 'Transport + collection centers', '#d9d9d9'),
            ('revenue', ['revenue'], 'Material revenue', '#2166ac')]
    fig = plt.figure(figsize=(TEXT_W, 8.4))
    gs = fig.add_gridspec(3, 3, height_ratios=[1.05, 0.95, 0.95], hspace=0.75, wspace=0.10)
    net_axes, cost_axes, mat_axes = [], [], []
    reg0 = REGIONS[0]
    for c_, (cfg, lab, _) in enumerate(CFG_ORDER):
        # (a) network
        ax = fig.add_subplot(gs[0, c_]); net_axes.append(ax)
        if (reg0, lab) not in rows3:
            ax.axis('off'); continue
        row = rows3[reg0, lab]
        v = vrs[(vrs.preset == reg0) & np.isclose(vrs.rho, RHO_NET) & (vrs.k == row.k)]
        ks = sorted({k_cfg[rg, lab] for rg in REGIONS})
        ktxt = f'k={ks[0]}' if len(ks) == 1 else 'k=' + ', '.join(str(x) for x in ks)
        draw_network(ax, v, f'{lab} ($\\rho={RHO_NET:.1f}$, ${ktxt}$)')
        ax.text(0.5, -0.01, f'NCM811 {row.t_NCM_Pyro + row.t_NCM_Hydro:,.0f} t, LFP {row.t_LFP_Pyro + row.t_LFP_Hydro:,.0f} t',
                ha='center', va='top', fontsize=7, transform=ax.transAxes)
        # (b) cost decomposition per regional parameter set; net f1 as a diamond
        ax = fig.add_subplot(gs[1, c_], sharey=cost_axes[0] if cost_axes else None); cost_axes.append(ax)
        for xi, reg in enumerate(REGIONS):
            if (reg, lab) not in rows3:
                continue
            r_ = rows3[reg, lab]; up = dn = 0.0
            for key, cols, clab, col in COST:
                v_ = sum(r_[f'cost_{c}_MM'] for c in cols)
                if v_ >= 0:
                    ax.bar(xi, v_, bottom=up, color=col, edgecolor=INK, lw=0.4, width=0.55); up += v_
                else:
                    ax.bar(xi, v_, bottom=dn, color=col, edgecolor=INK, lw=0.4, width=0.55); dn += v_
            ax.plot(xi, r_.f1, marker='D', ms=6, color='white', mec=INK, mew=1.2, zorder=5)
            ax.annotate(f'{r_.f1:.1f}', (xi + 0.29, r_.f1), xytext=(2, 0), textcoords='offset points', va='center', fontsize=7,
                        fontweight='bold')
        ax.axhline(0, color=INK, lw=0.8)
        ax.set_xticks(range(len(REGIONS))); ax.set_xticklabels(REGIONS); no_minor(ax, 'x')
        ax.set_xlim(-0.5, len(REGIONS) - 0.2)
        ax.set_title(f'{lab} ($\\rho={RHO_NET:.1f}$, ${ktxt}$)', fontsize=8)
        if c_:
            ax.tick_params(labelleft=False)
        # (c) material value recovered / not recovered
        ax = fig.add_subplot(gs[2, c_], sharey=mat_axes[0] if mat_axes else None); mat_axes.append(ax)
        regs_b = bar_regions
        for xi, reg in enumerate(regs_b):
            if (reg, lab) not in val3:
                continue
            rec, lost = val3[reg, lab]; up = dn = 0.0
            for g_ in GRP:
                if rec[g_] > 1e-6:
                    ax.bar(xi, rec[g_], bottom=up, color=GCOL[g_], edgecolor=INK, lw=0.4, width=0.5); up += rec[g_]
                if lost[g_] > 1e-6:
                    ax.bar(xi, -lost[g_], bottom=dn, color=GCOL[g_], edgecolor=INK, lw=0.4, width=0.5,
                           hatch='////', alpha=0.75); dn -= lost[g_]
            ax.text(xi, up + 0.12, f'{up:.1f}', ha='center', va='bottom', fontsize=7)
            ax.text(xi, dn - 0.12, f'{-dn:.1f}', ha='center', va='top', fontsize=7)
        ax.axhline(0, color=INK, lw=0.8)
        ax.set_xticks(range(len(regs_b)))
        ax.set_xticklabels(['all parameter sets'] if same else regs_b, fontsize=7); no_minor(ax, 'x')
        ax.set_xlim(-0.9, len(regs_b) - 0.1)
        ax.set_title(f'{lab} ($\\rho={RHO_NET:.1f}$, ${ktxt}$)', fontsize=8)
        if c_:
            ax.tick_params(labelleft=False)
    cost_axes[0].set_ylabel('Annual cost and revenue\n(MM USD yr$^{-1}$)')
    mat_axes[0].set_ylabel('Material value (MM USD yr$^{-1}$)\nrecovered (+) / not recovered ($-$)')
    lo, hi = cost_axes[0].get_ylim(); cost_axes[0].set_ylim(lo * 1.08, hi * 1.10)
    lo, hi = mat_axes[0].get_ylim(); mat_axes[0].set_ylim(lo * 1.15, hi * 1.15)
    pos_a, pos_b, pos_c = net_axes[0].get_position(), cost_axes[0].get_position(), mat_axes[0].get_position()
    fig.legend(handles=[Line2D([], [], color=CHEM_COLOR['NCM'], lw=1.2, label='NCM811 LIB-packs'),
                        Line2D([], [], color=CHEM_COLOR['LFP'], lw=1.2, ls='--', label='LFP LIB-packs'),
                        Line2D([], [], color='#8a8a8a', lw=1.2, label='recovered materials'),
                        Patch(facecolor='white', edgecolor=MUTED, ls='--', label='not opened / not used')],
               loc='lower center', bbox_to_anchor=(0.5, pos_a.y1 + 0.022), ncol=4, fontsize=7, frameon=False,
               handlelength=1.8, columnspacing=1.4)
    fig.legend(handles=[Patch(facecolor=col, edgecolor=INK, label=clab) for _, _, clab, col in COST] +
                       [Line2D([], [], marker='D', ls='', mfc='white', mec=INK, mew=1.2, label='net cost, $f_1$')],
               loc='upper center', bbox_to_anchor=(0.5, pos_b.y0 - 0.035), ncol=4, fontsize=7, frameon=False,
               columnspacing=1.2)
    fig.legend(handles=[Patch(facecolor=GCOL[g_], edgecolor=INK, label=g_) for g_ in GRP] +
                       [Patch(facecolor='white', edgecolor=INK, hatch='////', label='not recovered')],
               loc='upper center', bbox_to_anchor=(0.5, pos_c.y0 - 0.025), ncol=4, fontsize=7, frameon=False,
               columnspacing=1.2)
    for lt, pos in zip('abc', (pos_a, pos_b, pos_c)):
        panel_letter(fig, 0.0, pos.y1 + 0.012, f'({lt})')
    save(fig, 'fig3_configurations')

    # Fig 4 (Tornado + Morris)
    tor_f = D / f'tornado_raw_{MODE}.csv'
    mor_f = D / f'morris_all_{MODE}.csv'
    if tor_f.exists() and mor_f.exists():
        t = pd.read_csv(tor_f)
        t = t[np.isclose(t.rho, 0.7) & (t.infeasible == 0)]
        ft = t.groupby(['factor', 'level']).agg(f1=('pct_f1_gross', 'mean'), f2=('pct_f2', 'mean')).reset_index()
        REAL = [s['key'] for s in W.EMPIRICAL_SPECS]
        LOW, HIGH = '#2A6FD6', '#E8642C'
        fig = plt.figure(figsize=(TEXT_W, 8.8))
        gs = fig.add_gridspec(2, 2, height_ratios=[1.0, 1.15], hspace=0.30, wspace=0.40)

        def tpanel(a, col, keys, title, xlabel):
            dd = ft[ft.factor.isin(keys)].pivot(index='factor', columns='level', values=col)
            dd['span'] = (dd['high'] - dd['low']).abs()
            dd = dd[dd.span > 1e-6].sort_values('span')
            y = np.arange(len(dd))
            for i, (_, r) in enumerate(dd.iterrows()):
                a.plot([r.low, r.high], [i, i], color='#d0d0cc', lw=3, solid_capstyle='round', zorder=1)
            a.scatter(dd.low, y, s=22, color=LOW, zorder=3, label='low level', edgecolor='white', linewidth=1)
            a.scatter(dd.high, y, s=22, color=HIGH, zorder=3, label='high level', edgecolor='white', linewidth=1)
            a.axvline(0, color='#555', lw=0.8, zorder=0)
            a.set_yticks(y); a.set_yticklabels([W.FACTOR_SYM[k] for k in dd.index], fontsize=8.5); no_minor(a, 'y')
            a.set_title(title, fontsize=8); a.set_xlabel(xlabel)
            a.grid(axis='x', color='#ececec', lw=0.6); a.set_axisbelow(True)
            for sp in ['top', 'right']:
                a.spines[sp].set_visible(False)

        x1 = r'Change in $f_1$ (% of gross system cost)'
        x2 = r'Change in $f_2$ vs baseline (%)'
        a0 = fig.add_subplot(gs[0, 0]); a1 = fig.add_subplot(gs[0, 1])
        tpanel(a0, 'f1', REAL, r'Cost ($f_1$), $\rho=0.7$, $k=1$', x1)
        tpanel(a1, 'f2', REAL, r'Environmental indicator ($f_2$), $\rho=0.7$, $k=1$', x2)
        a0.legend(loc='lower right', frameon=False)

        m = pd.read_csv(mor_f)
        m = m[m.rho > 0]
        OBJ = [('f1', 'Cost, $f_1$ (MM USD)\ncost optimum')] + [(f'tau_{e}', IMP_LAB[e] + '\nenvironmental optimum') for e in W.IMPACTS]
        sub = gs[1, :].subgridspec(2, 3, wspace=0.75, hspace=0.75)
        mor_axes = []
        for ai, (obj, lab) in enumerate(OBJ):
            ax = fig.add_subplot(sub[ai // 3, ai % 3]); mor_axes.append(ax)
            mu, sg = f'mu_star_{obj}', f'sigma_{obj}'
            avg = m.groupby('factor')[mu].mean()
            kept = [f for f in avg.sort_values(ascending=False).index if avg[f] > 1e-2 * max(avg.max(), 1e-12)][:8]
            y = np.arange(len(kept)); bh = 0.27
            for ri, reg in enumerate(REGIONS):
                s = m[m.preset == reg].groupby('factor')[[mu, sg]].mean().reindex(kept)
                ax.barh(y + (ri - 1) * bh, s[mu], xerr=s[sg], height=bh, color=REGION_COLOR[reg],
                        label=reg if ai == 0 else None, error_kw=dict(lw=0.7, ecolor=MUTED, capsize=1.5))
            if obj != 'f1':
                ax.ticklabel_format(style='sci', axis='x', scilimits=(0, 0))
            ax.set_yticks(y); ax.set_yticklabels([W.FACTOR_SYM[f] for f in kept], fontsize=8.5); no_minor(ax, 'y')
            ax.invert_yaxis(); ax.set_xlim(left=0); ax.set_title(lab, fontsize=8); ax.set_xlabel(r'$\bar\mu^*$')
        fig.legend(*mor_axes[0].get_legend_handles_labels(), loc='upper center', ncol=3,
                   bbox_to_anchor=(0.5, mor_axes[-1].get_position().y0 - 0.045), title='Regional parameter set')
        pb = mor_axes[0].get_position()
        fig.text(0.5, pb.y1 + 0.045, r'Morris $\bar\mu^*$, mean over $\rho = 0.1, \dots, 1.0$', ha='center', fontsize=8)
        panel_letter(fig, 0.0, a0.get_position().y1 + 0.02, '(a)'); panel_letter(fig, 0.0, pb.y1 + 0.045, '(b)')
        save(fig, 'fig4_sensitivity')
    else:
        print('Fig 4 skipped: Tornado/Morris results missing for mode', MODE)

    # Fig 5: (a) terms of f1 and net f1 for rho = 0.3, 0.7, 1.0 (rows) and k = 0, 5, 10 (hatching), per parameter set;
    #        (b) impacts per category vs rho at k = 0 and k = 10
    TERMS5 = [('processing_var', 'Variable processing', '#b2182b'), ('battery_fee', 'Battery fee', '#d6604d'),
              ('packaging', 'Packaging', '#f4a582'), ('trans_CC_RP', 'Transport CC–RP', '#d9d9d9'),
              ('trans_RP_CP', 'Transport RP–CP', '#bdbdbd'), ('fixed_ACC', 'Capital (ACC)', '#92c5de'),
              ('fixed_FCOP', 'Fixed operating (FCOP)', '#4393c3'), ('fixed_CC', 'Collection centers', '#969696'),
              ('revenue', 'Material revenue', '#2166ac')]
    XLAB5 = [l for _, l, _ in TERMS5] + [r'Net, $f_1$']
    RHO5 = [0.3, 0.7, 1.0]
    K5 = [(0, ''), (5, '////'), (W.NUM_POINTS, 'xxxx')]
    # impacts in readable units: L -> ML, kg -> kt, MJ -> TJ, g -> t
    UNIT5 = {'Water': (1e6, 'Water (ML)'), 'CO2': (1e6, r'CO$_2$ (kt)'), 'Energy': (1e6, 'Energy (TJ)'),
             'NOx': (1e6, r'NO$_x$ (t)'), 'SOx': (1e6, r'SO$_x$ (t)')}
    fig = plt.figure(figsize=(TEXT_W, 9.0))
    gs = fig.add_gridspec(2, 1, height_ratios=[2.9, 1], hspace=0.42)
    top = gs[0].subgridspec(len(RHO5), 3, hspace=0.28, wspace=0.08)
    bot = gs[1].subgridspec(1, len(W.IMPACTS), wspace=0.55)
    tax = []
    bw = 0.8 / len(K5)
    for ri, r in enumerate(RHO5):
        for i, reg in enumerate(REGIONS):
            ax = fig.add_subplot(top[ri, i], sharey=tax[0] if tax else None); tax.append(ax)
            xs = np.arange(len(TERMS5) + 1)
            for j, (k, hat) in enumerate(K5):
                row = par[(par.preset == reg) & (par.k == k) & np.isclose(par.rho, r)].iloc[0]
                vals = [row[f'cost_{t}_MM'] for t, _, _ in TERMS5] + [row.f1]
                ax.bar(xs + (j - (len(K5) - 1) / 2) * bw, vals, width=bw,
                       color=[c for _, _, c in TERMS5] + ['white'], edgecolor=INK, lw=0.4, hatch=hat)
            ax.axhline(0, color=INK, lw=0.6)
            ax.axvline(len(TERMS5) - 0.5, color=MUTED, lw=0.5, ls=':')
            ax.set_xticks(xs); no_minor(ax, 'x'); ax.set_xlim(-0.6, len(TERMS5) + 0.6)
            if ri == len(RHO5) - 1:
                ax.set_xticklabels(XLAB5, fontsize=7, rotation=60, ha='right', rotation_mode='anchor')
            else:
                ax.tick_params(labelbottom=False)
            ax.set_title(f'{reg}, $\\rho={r:.1f}$', fontsize=8, pad=3)
            if i:
                ax.tick_params(labelleft=False)
            elif ri == 1:
                ax.set_ylabel('Term of $f_1$ and net $f_1$ (MM USD yr$^{-1}$)\ncost (+) / revenue ($-$)')
    from matplotlib.patches import Patch
    hk = [Patch(facecolor='white', edgecolor=INK, hatch=h, label=f'$k={k}$' + (' (cost priority)' if k == 0 else
          (' (environmental priority)' if k == W.NUM_POINTS else ''))) for k, h in K5]
    p_top = tax[0].get_position()
    fig.legend(handles=hk, loc='lower center', bbox_to_anchor=(0.5, p_top.y1 + 0.022), ncol=3, frameon=False,
               title='Position on the Pareto front')
    KS = [(0, '-', 'o', 'k = 0 (cost priority)'), (W.NUM_POINTS, ':', '^', f'k = {W.NUM_POINTS} (environmental priority)')]
    bax = []
    for ai, e in enumerate(W.IMPACTS):
        ax = fig.add_subplot(bot[0, ai]); bax.append(ax)
        div, ulab = UNIT5[e]
        for reg in REGIONS:
            for k, ls, mk, klab in KS:
                s_ = par[(par.preset == reg) & (par.k == k) & (par.rho > 0)].sort_values('rho')
                ax.plot(s_.rho, s_[f'tau_{e}'] / div, ls=ls, marker=mk, ms=2.5, lw=0.9, color=REGION_COLOR[reg],
                        label=f'{reg}, {klab}')
        ax.set_xticks([0.2, 0.6, 1.0]); ax.set_xlim(0.05, 1.05); ax.set_ylim(bottom=0)
        ax.set_xlabel(r'$\rho$'); ax.set_title(ulab, fontsize=8, pad=3)
        if ai == 0:
            ax.set_ylabel('Impact per year')
    pb = bax[0].get_position()
    fig.legend(*bax[-1].get_legend_handles_labels(), loc='upper center', ncol=3,
               bbox_to_anchor=(0.5, pb.y0 - 0.045), title='Regional parameter set and position on the Pareto front')
    panel_letter(fig, 0.0, p_top.y1 + 0.03, '(a)'); panel_letter(fig, 0.0, pb.y1 + 0.02, '(b)')
    save(fig, 'fig5_cost_impacts')


def make_design_sweep_figure(results_dir, mode='eq'):
    """SM figure: response of f1, f2 and technology to the design (scenario) parameters."""
    D = Path(results_dir)
    _OUT['dir'] = D / 'figures_SM'
    _OUT['dir'].mkdir(parents=True, exist_ok=True)
    f = D / f'design_sweep_{mode}.csv'
    if not f.exists():
        print('Design-sweep figure skipped: missing', f)
        return
    s = pd.read_csv(f, keep_default_na=False, na_values=[''])
    s = s[s.infeasible == 0]
    keys = [sp['key'] for sp in W.DESIGN_SPECS]
    xlab = {'psi_total': 'Supply volume (multiplier of base)', 'psi_NCM_share': 'NCM811 share of supplied LIB-pack mass',
            'geo_scale': 'Distance scale (multiplier)'}
    fig, ax = plt.subplots(2, len(keys), figsize=(TEXT_W, 4.2))
    for c, key in enumerate(keys):
        for reg in REGIONS:
            g = s[(s.factor == key) & (s.preset == reg)].sort_values('level')
            ax[0, c].plot(g.level, g.f1, marker='o', ms=4, color=REGION_COLOR[reg], label=reg)
            ax[1, c].plot(g.level, g.f2, marker='o', ms=4, color=REGION_COLOR[reg], label=reg)
            for x_, y_, t_ in zip(g.level, g.f1, g.tech):
                ax[0, c].annotate(CFG.get(t_, t_)[0], (x_, y_), xytext=(0, 5), textcoords='offset points',
                                  ha='center', fontsize=7, color=REGION_COLOR[reg])
        ax[0, c].set_title(W.FACTOR_SYM[key] + ' (design scenario)', fontsize=8)
        ax[1, c].set_xlabel(xlab.get(key, key))
    ax[0, 0].set_ylabel(r'Cost, $f_1$ (MM USD yr$^{-1}$)')
    ax[1, 0].set_ylabel(r'Environmental indicator, $f_2$')
    fig.suptitle(r'Scenario sweeps over design parameters ($\rho = 0.7$, $k = 1$; letters: H = Hydro, P = Pyro, B = both)',
                 fontsize=8)
    plt.tight_layout()
    fig.legend(*ax[0, 0].get_legend_handles_labels(), title='EverBatt parameter set', loc='upper center',
               bbox_to_anchor=(0.5, 0.0), ncol=3)
    save(fig, f'figS_design_sweeps_{mode}')
