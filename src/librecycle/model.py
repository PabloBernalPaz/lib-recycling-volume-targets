"""librecycle.model -- bi-objective MILP for chemistry- and technology-disaggregated
lithium-ion battery (LIB) recycling under a volume-based recycling target.

The model chooses which collection centres to open, which recycling technology
(pyrometallurgical, "Pyro"; hydrometallurgical, "Hydro") treats each chemistry (NCM, LFP),
and where recovered materials are sold, minimising
  f1 = annual net cost (MM USD/yr) and
  f2 = normalised weighted environmental impact (water, CO2, energy, NOx, SOx), each impact scaled
       between its lowest and highest value in the payoff table (solutions of min f1 and min tau_e),
subject to a recycling target rho (Eq. 5: share of available packs that must be processed).

All process data (costs, recoveries, environmental factors, pack composition) come from
EverBatt 2023 (Argonne National Laboratory) and are stored as CSV files in data/.

Contents: the MILP with Eq. (5) as an equality (mode='eq', used in the paper) or as a minimum
(mode='geq'); the epsilon-constraint sweep, with the cost bounds between min f1 and the lowest f1
among the solutions of min f2; indicators per solution (processed share, metals
recovered, recovery against Regulation (EU) 2023/1542, cost decomposition); the Tornado and Morris
analyses over empirical parameters with literature-based ranges (data/sensitivity_ranges.csv);
one-at-a-time sweeps over design parameters (supply volume, chemistry mix, distances); the cost
optimum as a function of the payment received for LFP packs; the front under four normalisation
references of f2; and the
net cost per LIB-pack with the threshold target of the technology-switching rule.

All functions named job_* are module-level so they can run in parallel with
ProcessPoolExecutor (also on Windows, which uses 'spawn'). Each Gurobi model uses one
thread; parallelism is across processes (one per CPU core).
"""
import os
os.environ.setdefault('KMP_DUPLICATE_LIB_OK', 'TRUE')

import json
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from gurobipy import Env, GRB, Model, quicksum

warnings.filterwarnings('ignore')

# Configuration
ROOT = Path(__file__).resolve().parents[2]          # repository root
DATA = ROOT / 'data'
REGION_DIR = DATA / 'regions'
RAW_JSON = DATA / 'everbatt2023' / 'everbatt2023_runs_raw.json'
COST_JSON = DATA / 'everbatt2023' / 'everbatt2023_cost_breakdown.json'
RANGES_CSV = DATA / 'sensitivity_ranges.csv'

PRESETS = ['US', 'China', 'Korea']
RHO_LIST = [float(round(x, 1)) for x in np.linspace(0.0, 1.0, 11)]
NUM_POINTS = 10                                       # Pareto points per rho: k = 0..NUM_POINTS
IMPACTS = ['Water', 'CO2', 'Energy', 'NOx', 'SOx']
BASE_WEIGHTS = {e: 1 / len(IMPACTS) for e in IMPACTS}
NCM_VARIANTS = ['NCM811', 'NCM622', 'NCM111']        # NCM811 = base case

GAMMA = 1e5            # big-M for activation constraints
N_I = 8                # maximum number of collection centres that can be opened
N_J = 2                # maximum number of technologies
SCALE = 1e6            # f1 reported in MM USD/yr
EPS = 1e-8
F1_SLACK = 1e-6        # 1 USD slack on the epsilon bound (avoids numerical infeasibility at k = 0)
MIP_GAP = 1e-4
ANCHOR_MIP_GAP = 1e-9  # min f2 of the environmental anchor only (min_f2_least_cost)
F2_SLACK = 1e-6        # slack on f2 = f2* when f1 is minimised among the solutions of min f2
TIME_LIMIT = 120       # s per MILP
THREADS = 1            # per model; parallelism is across processes

RHO_BASIS = 'count'    # 'count' = Eq. (5) in number of packs (paper); 'mass' = in tonnes

USED_TOL_T = 1e-3      # t: threshold to count a technology as "used" (ignores numerical residuals)

CRITICAL = ['Li', 'Co', 'Ni', 'Mn']
# Regulation (EU) 2023/1542, Annex XII Part C: material recovery targets
EU_MATERIAL_TARGETS = {2027: {'Co': 0.90, 'Ni': 0.90, 'Cu': 0.90, 'Li': 0.50},
                       2031: {'Co': 0.95, 'Ni': 0.95, 'Cu': 0.95, 'Li': 0.80}}
# Annex XII Part B: recycling efficiency for lithium-based batteries (average % by weight)
EU_RE_TARGETS = {2025: 0.65, 2030: 0.70}

_LOC = {'US': 'U.S.', 'China': 'China', 'Korea': 'Korea'}          # EverBatt location names
_VAR_KEY = {'NCM811': 'NMC(811)', 'NCM622': 'NMC(622)', 'NCM111': 'NMC(111)'}   # EverBatt chemistry names


# Gurobi
_ENV = None


def _env():
    global _ENV
    if _ENV is None:
        _ENV = Env(empty=True)
        _ENV.setParam('OutputFlag', 0)
        _ENV.start()
    return _ENV


def _new_model(name):
    m = Model(name, env=_env())
    m.setParam('OutputFlag', 0)
    m.setParam('MIPGap', MIP_GAP)
    m.setParam('TimeLimit', TIME_LIMIT)
    m.setParam('Threads', THREADS)
    return m


def _is_ok(status):
    return status in (GRB.OPTIMAL, GRB.SUBOPTIMAL)


# Data loading
def _cf_split(preset, variant):
    """ACC and FCOP per technology from the raw EverBatt runs (50/50 mass-mix run)."""
    if not RAW_JSON.exists():
        return None
    R = json.load(open(RAW_JSON, encoding='utf-8'))
    d = R[f'mix|{_VAR_KEY[variant]}+LFP|{_LOC[preset]}']
    return {
        'ACC': {'Pyro': d['pyro_cm']['ACC'], 'Hydro': d['hydro_cm']['ACC'] + d['pre']['ACC']},
        'FCOP': {'Pyro': d['pyro_cm']['FCOP'], 'Hydro': d['hydro_cm']['FCOP'] + d['pre']['FCOP']},
        'raw': {s: {k: d[s][k] for k in ('ACC', 'FCOP', 'VCOP', 'TCI', 'FCI', 'WC')}
                for s in ('pyro_cm', 'hydro_cm', 'pre')},
        'labor': d.get('labor'), 'maint': d.get('maint'),
    }


def _csv(preset, name):
    return pd.read_csv(REGION_DIR / preset / name, keep_default_na=False, na_values=[''], float_precision='round_trip')


def load_region(preset, ncm_variant='NCM811'):
    """Read data/regions/<preset>/*.csv into the model data dictionary.
    ncm_variant = 'NCM622' or 'NCM111' applies variant_<ncm_variant>.csv (NCM grade scenarios)."""
    par = _csv(preset, 'parameters.csv')
    p = {str(k).strip(): float(v) for k, v in zip(par['parameter'], par['value'])}
    A, J = ['NCM', 'LFP'], ['Pyro', 'Hydro']

    bq = _csv(preset, 'supply_packs_per_year.csv')
    I = bq['collection_centre'].astype(str).tolist()
    psi = {(a, i): float(bq.loc[bq['collection_centre'] == i, a].iat[0]) for a in A for i in I}

    mf = _csv(preset, 'composition_mass_fraction.csv')
    K = mf['material'].astype(str).tolist()
    Theta = {(k, a): float(mf.loc[mf['material'] == k, a].iat[0]) for k in K for a in A}

    n = {}
    for a in A:
        for _, r in _csv(preset, f'recovery_{a}.csv').iterrows():
            for j in J:
                n[(str(r['material']), j, a)] = float(r[j])

    delta = {}
    for a in A:
        df = _csv(preset, f'impacts_{a}.csv')
        for _, r in df[df['indicator'].isin(IMPACTS)].iterrows():
            for j in J:
                delta[(r['indicator'], a, j)] = float(r[j])

    cp = _csv(preset, 'consumption_points.csv')
    L = cp['consumption_point'].astype(str).tolist()
    pp = _csv(preset, 'product_prices.csv')
    P = {(str(r['material']), j, l): float(r[f'{j}_USD_per_kg']) * 1000
         for _, r in pp.iterrows() for j in J for l in L}
    cc = _csv(preset, 'collection_centres.csv')
    DC = {(str(r['collection_centre']), j): float(r[f'DC_{j}_km']) for _, r in cc.iterrows() for j in J}
    DP = {(j, str(r['consumption_point'])): float(r[f'DP_{j}_km']) for _, r in cp.iterrows() for j in J}

    M = {'NCM': p['M_NCM'], 'LFP': p['M_LFP']}
    CF = {'Pyro': p['CF_Pyro'], 'Hydro': p['CF_Hydro']}
    CC = p['CC']
    CR = {(a, j): p[f'CR_{j}_{a}'] for a in A for j in J}
    Fee = {a: p[f'Fee_{a}'] for a in A}

    if ncm_variant != 'NCM811':
        v = _csv(preset, f'variant_{ncm_variant}.csv')
        vp = {str(k).split()[0]: float(val) for k, val in zip(v['parameter'], v['value'])}
        M['NCM'] = vp['M_NCM']
        CF = {'Pyro': vp['CF_Pyro'], 'Hydro': vp['CF_Hydro']}
        CC = vp['CC']
        CR[('NCM', 'Pyro')] = vp['CR_Pyro_NCM']
        CR[('NCM', 'Hydro')] = vp['CR_Hydro_NCM']
        Fee['NCM'] = vp['Fee_NCM']
        for k in K:
            Theta[(k, 'NCM')] = vp[f'theta_{k}']
            for j in J:
                n[(k, j, 'NCM')] = vp[f'eta_{j}_{k}']
        for e in IMPACTS:
            for j in J:
                delta[(e, 'NCM', j)] = vp[f'lambda_{j}_{e}']
        for i in I:
            psi[('NCM', i)] = vp['psi_NCM_per_centre']

    split = _cf_split(preset, ncm_variant)
    if split is not None:
        ACC, FCOP = split['ACC'], split['FCOP']
        for j in J:
            if abs(ACC[j] + FCOP[j] - CF[j]) > 1.0:
                raise ValueError(f'[{preset}/{ncm_variant}] ACC + FCOP of {j} does not match CF in parameters.csv')
    else:
        ACC, FCOP = dict(CF), {j: 0.0 for j in J}

    return dict(preset=preset, ncm_variant=ncm_variant, A=A, I=I, J=J, K=K, L=L, E=list(IMPACTS),
                psi=psi, Theta=Theta, n=n, DC=DC, DP=DP, P=P, delta=delta, M=M,
                CTC=p['CTC'], CTP=p['CTP'], C_pack=p['C_pack'],
                ACC=ACC, FCOP=FCOP, CC=CC, CR=CR, Fee=Fee, Q={j: p['Q'] for j in J},
                cf_detail=split)


def CF_of(d):
    return {j: d['ACC'][j] + d['FCOP'][j] for j in d['J']}


# Model
def build_model(d, rho=None, mode='eq', f1_bound=None, f1_sense='le'):
    """Build the MILP. mode: 'eq' (Eq. 5 as equality, formulation of the paper) or 'geq' (Eq. 5 as a minimum)."""
    A, I, J, K, L, E = d['A'], d['I'], d['J'], d['K'], d['L'], d['E']
    psi, Theta, n, M = d['psi'], d['Theta'], d['n'], d['M']
    DC, DP, P, delta = d['DC'], d['DP'], d['P'], d['delta']
    CF = CF_of(d)

    m = _new_model(f"WM_{d['preset']}")
    X = m.addVars(A, I, J, lb=0, name='X')
    x = m.addVars(I, vtype=GRB.BINARY, name='x')
    Y = m.addVars(K, J, lb=0, name='Y')
    y = m.addVars(J, vtype=GRB.BINARY, name='y')
    Z = m.addVars(K, J, L, lb=0, name='Z')
    z = m.addVars(L, vtype=GRB.BINARY, name='z')
    tau = m.addVars(E, lb=0, name='tau')
    N = m.addVars(A, I, lb=0, ub=1, name='N')

    f1 = (
        quicksum(d['CTC'] * M[a] * X[a, i, j] * DC[i, j] for a in A for i in I for j in J)
        + quicksum(d['CTP'] * Z[k, j, l] * DP[j, l] for k in K for j in J for l in L)
        + quicksum((d['CR'][a, j] + d['Fee'][a] + d['C_pack']) * M[a] * X[a, i, j]
                   for a in A for i in I for j in J)
        + quicksum(d['CC'] * x[i] for i in I)
        + quicksum(CF[j] * y[j] for j in J)
        - quicksum(P[k, j, l] * Z[k, j, l] for k in K for j in J for l in L)
    ) / SCALE

    m.addConstrs((quicksum(X[a, i, j] for j in J) == N[a, i] * psi[a, i] for a in A for i in I),
                 name='BatteryBalance')
    if rho is not None:
        w = (lambda a: 1.0) if RHO_BASIS == 'count' else (lambda a: M[a])
        lhs = quicksum(w(a) * X[a, i, j] for a in A for i in I for j in J)
        rhs = rho * sum(w(a) * psi[a, i] for a in A for i in I)
        if mode == 'eq':
            m.addConstr(lhs == rhs, name='RhoConstraint')
        elif mode == 'geq':
            m.addConstr(lhs >= rhs, name='RhoConstraint')
        else:
            raise ValueError("mode debe ser 'eq' o 'geq'")
    m.addConstrs((Y[k, j] == quicksum(X[a, i, j] * M[a] * n[k, j, a] * Theta[k, a] for a in A for i in I)
                  for k in K for j in J), name='MaterialRecovery')
    m.addConstrs((quicksum(Z[k, j, l] for l in L) == Y[k, j] for k in K for j in J), name='Shipment')
    m.addConstrs((quicksum(X[a, i, j] * M[a] for a in A for i in I) <= d['Q'][j] * y[j] for j in J),
                 name='Capacity')
    m.addConstrs((quicksum(X[a, i, j] for a in A for j in J) <= GAMMA * x[i] for i in I), name='ActX')
    m.addConstrs((quicksum(X[a, i, j] for a in A for i in I) <= GAMMA * y[j] for j in J), name='ActY')
    m.addConstr(quicksum(x[i] for i in I) <= N_I, name='NI')
    m.addConstr(quicksum(y[j] for j in J) <= N_J, name='NJ')
    m.addConstrs((quicksum(Z[k, j, l] for k in K for j in J) <= GAMMA * z[l] for l in L), name='ActZ')
    m.addConstrs((z[l] <= quicksum(Z[k, j, l] for k in K for j in J) for l in L), name='ActZ2')
    m.addConstrs((tau[e] == quicksum(delta[e, a, j] * X[a, i, j] * M[a] for a in A for i in I for j in J)
                  for e in E), name='Impacts')
    if f1_bound is not None:
        if f1_sense == 'eq':
            m.addConstr(f1 == f1_bound, name='fix_f1')
        else:
            m.addConstr(f1 <= f1_bound, name='eps_f1')
    m._X, m._x, m._Y, m._y, m._Z, m._z, m._N = X, x, Y, y, Z, z, N
    return m, f1, tau


# Indicators per solution
def extract_kpis(m, d, f1_expr):
    """KPIs of one solution. The cost components add up exactly to f1."""
    A, I, J, K, L, M = d['A'], d['I'], d['J'], d['K'], d['L'], d['M']
    X = {(a, i, j): m._X[a, i, j].X for a in A for i in I for j in J}
    Z = {(k, j, l): m._Z[k, j, l].X for k in K for j in J for l in L}
    yb = {j: int(round(m._y[j].X)) for j in J}
    xb = {i: int(round(m._x[i].X)) for i in I}
    CF = CF_of(d)

    out = {}
    n_tot = sum(d['psi'].values())
    mass_tot = sum(d['psi'][a, i] * M[a] for a in A for i in I)
    n_proc = sum(X.values())
    mass_aj = {(a, j): sum(X[a, i, j] for i in I) * M[a] for a in A for j in J}
    mass_proc = sum(mass_aj.values())
    out['n_proc'] = n_proc
    out['mass_proc_t'] = mass_proc
    out['rho_proc_count'] = n_proc / n_tot if n_tot else 0.0
    out['rho_proc_mass'] = mass_proc / mass_tot if mass_tot else 0.0
    for (a, j), v in mass_aj.items():
        out[f't_{a}_{j}'] = v
    for j in J:
        out[f'y_{j}'] = yb[j]
        out[f'used_{j}'] = int(sum(mass_aj[a, j] for a in A) > max(USED_TOL_T, 1e-4 * sum(mass_aj.values())))
    used = [j for j in J if out[f'used_{j}']]
    out['tech_config'] = 'None' if not used else ('Both' if len(used) == 2 else f'{used[0]}_only')
    out['n_CC_open'] = sum(xb.values())
    for a in A:
        out[f'share_proc_{a}'] = (sum(mass_aj[a, j] for j in J) / mass_proc) if mass_proc > 1e-9 else np.nan

    rec = {k: sum(m._Y[k, j].X for j in J) for k in K}
    inp = {k: sum(mass_aj[a, j] * d['Theta'][k, a] for a in A for j in J) for k in K}
    for k in K:
        out[f'rec_{k}_t'] = rec[k]
        out[f'rr_{k}'] = rec[k] / inp[k] if inp[k] > 1e-9 else np.nan   # overall recovery of the material
    out['crit_rec_t'] = sum(rec[k] for k in CRITICAL)
    out['crit_rec_per_t'] = out['crit_rec_t'] / mass_proc if mass_proc > 1e-9 else np.nan
    out['li_rec_t'] = rec['Li']
    out['li_rec_share_available'] = rec['Li'] / sum(d['psi'][a, i] * M[a] * d['Theta']['Li', a]
                                                     for a in A for i in I)
    # recycling efficiency (lower bound: only the 8 tracked materials)
    out['recycling_eff_tracked'] = sum(rec.values()) / mass_proc if mass_proc > 1e-9 else np.nan
    for yr, tg in EU_MATERIAL_TARGETS.items():
        ok = [out[f'rr_{k}'] >= v - 1e-9 for k, v in tg.items() if not np.isnan(out[f'rr_{k}'])]
        out[f'EU{yr}_material_ok'] = int(all(ok)) if ok else np.nan

    # cost decomposition (USD)
    c = {}
    c['trans_CC_RP'] = sum(d['CTC'] * M[a] * X[a, i, j] * d['DC'][i, j] for a in A for i in I for j in J)
    c['trans_RP_CP'] = sum(d['CTP'] * Z[k, j, l] * d['DP'][j, l] for k in K for j in J for l in L)
    c['processing_var'] = sum(d['CR'][a, j] * mass_aj[a, j] for a in A for j in J)
    c['battery_fee'] = sum(d['Fee'][a] * mass_aj[a, j] for a in A for j in J)
    c['packaging'] = d['C_pack'] * mass_proc
    c['fixed_ACC'] = sum(d['ACC'][j] * yb[j] for j in J)
    c['fixed_FCOP'] = sum(d['FCOP'][j] * yb[j] for j in J)
    c['fixed_CC'] = d['CC'] * sum(xb.values())
    c['revenue'] = -sum(d['P'][k, j, l] * Z[k, j, l] for k in K for j in J for l in L)
    for k_, v in c.items():
        out[f'cost_{k_}_MM'] = v / SCALE
    out['gross_cost_MM'] = sum(v for k_, v in c.items() if k_ != 'revenue') / SCALE
    out['f1_check_MM'] = sum(c.values()) / SCALE
    _ = f1_expr  # f1 ya se registra aparte
    del CF
    return out


def extract_vars(m, d, base):
    """Decision variables in long format (for network diagrams)."""
    A, I, J, K, L = d['A'], d['I'], d['J'], d['K'], d['L']
    rows = []
    for (a, i, j), v in m._X.items():
        rows.append({**base, 'var_type': 'X', 'idx_1': a, 'idx_2': i, 'idx_3': j, 'value': v.X})
    for i, v in m._x.items():
        rows.append({**base, 'var_type': 'x', 'idx_1': i, 'idx_2': '', 'idx_3': '', 'value': v.X})
    for j, v in m._y.items():
        rows.append({**base, 'var_type': 'y', 'idx_1': j, 'idx_2': '', 'idx_3': '', 'value': v.X})
    for (k, j, l), v in m._Z.items():
        rows.append({**base, 'var_type': 'Z', 'idx_1': k, 'idx_2': j, 'idx_3': l, 'value': v.X})
    for l, v in m._z.items():
        rows.append({**base, 'var_type': 'z', 'idx_1': l, 'idx_2': '', 'idx_3': '', 'value': v.X})
    return rows


# Epsilon-constraint sweep for one recycling target
def _f2_terms(d, tau, bounds, weights, rho):
    """Weighted terms of f2, (tau_e - tau_min) / (tau_max - tau_min), for rho > 0. All categories enter:
    a missing or zero normalisation range raises an error instead of dropping the category.
    rho = 0 has no terms (f2 = 0 by definition, see _f2_objective)."""
    terms = []
    for e in d['E']:
        tmin, tmax = bounds[e]['min'], bounds[e]['max']
        if tmin is None or tmax is None or tmax - tmin < EPS:
            raise ValueError(f"f2 normalisation: zero or missing range (region {d['preset']}, {d['ncm_variant']}, "
                             f"rho = {rho}, impact {e}): tau_min = {tmin}, tau_max = {tmax}")
        terms.append(weights.get(e, 0) * (tau[e] - tmin) / (tmax - tmin))
    return terms


def _f2_objective(d, f1, tau, bounds, weights, rho):
    """(objective, is_f2) of the environmental problem. At rho = 0 nothing has to be processed, the payoff table is
    degenerate and f2 = 0 by definition: the cost optimum is returned (objective f1)."""
    if rho == 0:
        return f1, False
    return quicksum(_f2_terms(d, tau, bounds, weights, rho)), True


def min_f1(d, rho, mode):
    m, f1, tau = build_model(d, rho=rho, mode=mode)
    m.setObjective(f1, GRB.MINIMIZE)
    m.optimize()
    if not _is_ok(m.status):
        m.dispose()
        return None, None
    val = f1.getValue()
    k = extract_kpis(m, d, f1)
    m.dispose()
    return val, k


def payoff_table(d, rho, mode):
    """Payoff table of one data set, target and mode: 6 rows (solution of min f1 and of min tau_e for each impact),
    with the five impacts, f1 and the technology of each solution. Only the impacts are used by the model; f1 of the
    min tau_e rows is that of the solution found and may include plants or centres open without use."""
    rows = []
    for sol in ['f1'] + list(d['E']):
        m, f1, tau = build_model(d, rho=rho, mode=mode)
        m.setObjective(f1 if sol == 'f1' else tau[sol], GRB.MINIMIZE)
        m.optimize()
        if not _is_ok(m.status):
            m.dispose()
            raise RuntimeError(f"payoff table: min {sol} not solved (region {d['preset']}, rho = {rho}, mode {mode})")
        rows.append(dict(preset=d['preset'], ncm_variant=d['ncm_variant'], mode=mode, rho=rho, solution=f'min_{sol}',
                         **{f'tau_{e}': tau[e].X for e in d['E']}, f1=f1.getValue(),
                         tech_config=extract_kpis(m, d, f1)['tech_config']))
        m.dispose()
    return rows


def bounds_from_payoff(rows, impacts=IMPACTS):
    """tau_min and tau_max = lowest and highest value of each impact (column) of the payoff table."""
    return {e: {'min': min(r[f'tau_{e}'] for r in rows), 'max': max(r[f'tau_{e}'] for r in rows)} for e in impacts}


def tau_bounds_for_rho(d, rho, mode):
    """Normalisation references of f2 (tau_min, tau_max) from the payoff table of this data set, target and mode."""
    return bounds_from_payoff(payoff_table(d, rho, mode), d['E'])


def min_f2_least_cost(d, rho, mode, bounds, weights):
    """Cheapest solution among those of min f2 (rho > 0): (1) min f2 with ANCHOR_MIP_GAP; (2) min f1 subject to
    f2 <= f2* + F2_SLACK. f2 does not depend on the opening decisions, so min f2 alone may leave a plant or a
    collection centre open without use, and its f1 would include that fixed cost.
    Returns (model, f1, f2) at the solution of step 2 (the caller disposes the model), or None if not solved."""
    m, f1, tau = build_model(d, rho=rho, mode=mode)
    f2 = quicksum(_f2_terms(d, tau, bounds, weights, rho))
    m.setParam('MIPGap', ANCHOR_MIP_GAP)
    m.setObjective(f2, GRB.MINIMIZE)
    m.optimize()
    if not _is_ok(m.status):
        m.dispose()
        return None
    m.addConstr(f2 <= m.ObjVal + F2_SLACK, name='fix_f2')
    m.setParam('MIPGap', MIP_GAP)
    m.setObjective(f1, GRB.MINIMIZE)
    m.optimize()
    if not _is_ok(m.status):
        m.dispose()
        return None
    return m, f1, f2


def anchor_f1_max(d, rho, mode, bounds, weights):
    """Upper cost bound of the sweep (eps at k = num_points): lowest f1 among the solutions that minimise f2.
    At rho = 0, f2 = 0 for every solution and the bound is min f1."""
    if rho == 0:
        return min_f1(d, rho, mode)[0]
    sol = min_f2_least_cost(d, rho, mode, bounds, weights)
    if sol is None:
        return None
    val = sol[1].getValue()
    sol[0].dispose()
    return val


def solve_rho(d, rho, mode, weights=None, num_points=NUM_POINTS,
              keep_vars=False, tag='base', bounds=None):
    """One target rho: (1) min f1; (2) normalisation references from the payoff table; (3) epsilon sweep k = 0..num_points,
    min f2 s.t. f1 <= eps_k, with eps_k evenly spaced between min f1 (k = 0) and the lowest f1 among the solutions of
    min f2 (k = num_points, anchor_f1_max). The sweep has no lexicographic stage. f2 = 0 at rho = 0.
    bounds: other normalisation references {impact: {'min', 'max'}} in place of those of the payoff table.
    Returns (records, vars_rows, bounds)."""
    weights = weights or BASE_WEIGHTS
    f1_lo, _ = min_f1(d, rho, mode)
    if f1_lo is None:
        return [], [], {}
    bounds = bounds or tau_bounds_for_rho(d, rho, mode)
    f1_hi = anchor_f1_max(d, rho, mode, bounds, weights)
    if f1_hi is None:
        return [], [], bounds
    recs, vrows = [], []
    for k in range(num_points + 1):
        fb = f1_lo + (k / num_points) * (f1_hi - f1_lo)
        m, f1, tau = build_model(d, rho=rho, mode=mode, f1_bound=fb + F1_SLACK, f1_sense='le')
        obj, is_f2 = _f2_objective(d, f1, tau, bounds, weights, rho)
        m.setObjective(obj, GRB.MINIMIZE)
        m.optimize()
        if not _is_ok(m.status):
            m.dispose()
            continue
        f2_val = max(m.ObjVal, 0.0) if is_f2 else 0.0
        base = dict(scenario=tag, preset=d['preset'], ncm_variant=d['ncm_variant'], mode=mode,
                    rho=rho, k=k, f1_bound=fb)
        rec = {**base, 'f1': f1.getValue(), 'f2_local': f2_val}
        for e in d['E']:
            rec[f'tau_{e}'] = tau[e].X
        rec.update(extract_kpis(m, d, f1))
        recs.append(rec)
        if keep_vars:
            vrows.extend(extract_vars(m, d, base))
        m.dispose()
    return recs, vrows, bounds


def global_bounds(df_pareto, impacts=IMPACTS):
    return {e: {'min': df_pareto[f'tau_{e}'].min(), 'max': df_pareto[f'tau_{e}'].max()} for e in impacts}


def add_global_f2(df, weights=None, gb=None, impacts=IMPACTS):
    """f2 normalised with a reference common to all rho values (reporting scale of figures and Tornado; the
    optimisation uses the payoff-table references of each rho, tau_bounds_for_rho).
    If gb is None it is computed from df; if given, it is kept fixed (Tornado, scenario sweeps)."""
    weights = weights or BASE_WEIGHTS
    df = df.copy()
    gb = gb or global_bounds(df, impacts)
    f2 = np.zeros(len(df))
    for e in impacts:
        lo, hi = gb[e]['min'], gb[e]['max']
        if pd.isna(lo) or pd.isna(hi) or abs(hi - lo) < EPS:
            df[f'tau_{e}_gnorm'] = 0.0
            continue
        df[f'tau_{e}_gnorm'] = (df[f'tau_{e}'] - lo) / (hi - lo)
        f2 += weights.get(e, 0) * df[f'tau_{e}_gnorm'].to_numpy()
    df['f2_global'] = np.maximum(f2, 0.0)
    return df, gb


# Parameter perturbations
def _copy(d):
    return {k: (dict(v) if isinstance(v, dict) else (list(v) if isinstance(v, list) else v))
            for k, v in d.items()}


def scale_tech(d, key, tech, f):
    e = _copy(d)
    if key in ('ACC', 'FCOP'):
        e[key][tech] = d[key][tech] * f
    elif key == 'CR':
        e['CR'] = {kk: (v * f if kk[1] == tech else v) for kk, v in d['CR'].items()}
    elif key == 'eta':
        e['n'] = {kk: (min(v * f, 1.0) if kk[1] == tech else v) for kk, v in d['n'].items()}
    elif key == 'lambda':
        e['delta'] = {kk: (v * f if kk[2] == tech else v) for kk, v in d['delta'].items()}
    else:
        raise KeyError(key)
    return e


def scale_fee(d, chem, f):
    e = _copy(d)
    e['Fee'][chem] = d['Fee'][chem] * f
    return e


def scale_price(d, mat, f):
    e = _copy(d)
    e['P'] = {kk: (v * f if kk[0] == mat else v) for kk, v in d['P'].items()}
    return e


def scale_cc(d, f):
    e = _copy(d)
    e['CC'] = d['CC'] * f
    return e


def scale_geo(d, f):
    e = _copy(d)
    e['DC'] = {kk: v * f for kk, v in d['DC'].items()}
    e['DP'] = {kk: v * f for kk, v in d['DP'].items()}
    return e


def scale_availability(d, f):
    e = _copy(d)
    e['psi'] = {kk: v * f for kk, v in d['psi'].items()}
    return e


def set_mass_share(d, share_ncm):
    """Set the NCM share of supplied MASS at every collection centre, keeping the total mass per centre."""
    e = _copy(d)
    M = d['M']
    for i in d['I']:
        mi = sum(d['psi'][a, i] * M[a] for a in d['A'])
        e['psi'][('NCM', i)] = share_ncm * mi / M['NCM']
        e['psi'][('LFP', i)] = (1 - share_ncm) * mi / M['LFP']
    return e


# Sensitivity factors. Ranges, type (empirical / design) and literature sources are read from
# data/sensitivity_ranges.csv; this table only defines the symbol and how each factor is applied.
_FACTOR_APPLY = {
    'CR_Pyro': (r'$C_{aj,Pyro}$', lambda d, f: scale_tech(d, 'CR', 'Pyro', f)),
    'CR_Hydro': (r'$C_{aj,Hydro}$', lambda d, f: scale_tech(d, 'CR', 'Hydro', f)),
    'ACC_Pyro': (r'$ACC_{Pyro}$', lambda d, f: scale_tech(d, 'ACC', 'Pyro', f)),
    'ACC_Hydro': (r'$ACC_{Hydro}$', lambda d, f: scale_tech(d, 'ACC', 'Hydro', f)),
    'FCOP_Pyro': (r'$FCOP_{Pyro}$', lambda d, f: scale_tech(d, 'FCOP', 'Pyro', f)),
    'FCOP_Hydro': (r'$FCOP_{Hydro}$', lambda d, f: scale_tech(d, 'FCOP', 'Hydro', f)),
    'CC': (r'$C_i$', lambda d, f: scale_cc(d, f)),
    'Fee_NCM': (r'$Fee_{NCM}$', lambda d, f: scale_fee(d, 'NCM', f)),
    'Fee_LFP': (r'$Fee_{LFP}$', lambda d, f: scale_fee(d, 'LFP', f)),
    'eta_Pyro': (r'$\eta_{Pyro}$', lambda d, f: scale_tech(d, 'eta', 'Pyro', f)),
    'eta_Hydro': (r'$\eta_{Hydro}$', lambda d, f: scale_tech(d, 'eta', 'Hydro', f)),
    'P_Li': (r'$P_{Li}$', lambda d, f: scale_price(d, 'Li', f)),
    'P_Co': (r'$P_{Co}$', lambda d, f: scale_price(d, 'Co', f)),
    'P_Ni': (r'$P_{Ni}$', lambda d, f: scale_price(d, 'Ni', f)),
    'P_Mn': (r'$P_{Mn}$', lambda d, f: scale_price(d, 'Mn', f)),
    'P_Cu': (r'$P_{Cu}$', lambda d, f: scale_price(d, 'Cu', f)),
    'lambda_Pyro': (r'$\lambda_{Pyro}$', lambda d, f: scale_tech(d, 'lambda', 'Pyro', f)),
    'lambda_Hydro': (r'$\lambda_{Hydro}$', lambda d, f: scale_tech(d, 'lambda', 'Hydro', f)),
    'psi_total': (r'$\psi_{total}$', lambda d, f: scale_availability(d, f)),
    'psi_NCM_share': (r'$\psi_{NCM}$', lambda d, f: set_mass_share(d, f)),
    'geo_scale': (r'$s_{geo}$', lambda d, f: scale_geo(d, f)),
}


def _load_factor_specs():
    rng = pd.read_csv(RANGES_CSV, keep_default_na=False, na_values=[''])
    missing = set(_FACTOR_APPLY) ^ set(rng['factor'])
    if missing:
        raise ValueError(f'sensitivity_ranges.csv and _FACTOR_APPLY do not match: {missing}')
    specs = []
    for _, r in rng.iterrows():
        sym, fn = _FACTOR_APPLY[r['factor']]
        specs.append(dict(key=r['factor'], sym=sym, type=r['type'], range=(float(r['low']), float(r['high'])),
                          apply=fn, note=r['rationale'], refs=r['refs'] if isinstance(r['refs'], str) else ''))
    return specs


FACTOR_SPECS = _load_factor_specs()                                   # all factors (file order)
EMPIRICAL_SPECS = [s for s in FACTOR_SPECS if s['type'] == 'empirical']   # uncertainty analysis
DESIGN_SPECS = [s for s in FACTOR_SPECS if s['type'] == 'design']         # scenario sweeps
FACTOR_SYM = {s['key']: s['sym'] for s in FACTOR_SPECS}


def _problem(specs):
    return {'num_vars': len(specs), 'names': [s['key'] for s in specs], 'bounds': [list(s['range']) for s in specs]}


MORRIS_PROBLEM = _problem(EMPIRICAL_SPECS)          # Morris: empirical factors only


def apply_factor_vector(d, vec, specs=None):
    """Apply a vector of factor levels in the order of `specs` (default: EMPIRICAL_SPECS).
    With FACTOR_SPECS, psi_total is applied before psi_NCM_share (file order)."""
    specs = EMPIRICAL_SPECS if specs is None else specs
    for spec, f in zip(specs, vec):
        d = spec['apply'](d, f)
    return d


# Parallel jobs
def job_base(args):
    """Base case for one rho: (preset, rho, mode, variant, keep_vars) -> (records, vars_rows)."""
    preset, rho, mode, variant, keep_vars = args
    d = load_region(preset, variant)
    recs, vrows, _ = solve_rho(d, rho, mode, keep_vars=keep_vars, tag='base')
    return recs, vrows


def job_payoff(args):
    """Payoff table of the base case: (preset, rho, mode, variant) -> 6 rows (rho > 0)."""
    preset, rho, mode, variant = args
    return payoff_table(load_region(preset, variant), rho, mode)


def _tornado_point(d, rho, mode, gb, k_ref):
    recs, _, _ = solve_rho(d, rho, mode, tag='tornado')
    if not recs:
        return None
    df = pd.DataFrame(recs)
    df, _ = add_global_f2(df, gb=gb)
    row = df[df['k'] == k_ref]
    if row.empty:
        return None
    r = row.iloc[0]
    return dict(f1=r['f1'], f2=r['f2_global'], gross=r['gross_cost_MM'], tech=r['tech_config'],
                rho_proc=r['rho_proc_count'])


def job_tornado(args):
    """One-at-a-time (Tornado) analysis over the EMPIRICAL factors at their literature-based bounds.
    (preset, rho, mode, gb, k_ref) -> rows (factor x {low, high})."""
    preset, rho, mode, gb, k_ref = args
    d0 = load_region(preset)
    base = _tornado_point(d0, rho, mode, gb, k_ref)
    rows = []
    if base is None:
        return rows
    for spec in EMPIRICAL_SPECS:
        for level, tag in zip(spec['range'], ('low', 'high')):
            r = _tornado_point(spec['apply'](d0, level), rho, mode, gb, k_ref)
            if r is None:
                rows.append(dict(preset=preset, rho=rho, mode=mode, factor=spec['key'], level=tag, infeasible=1))
                continue
            rows.append(dict(
                preset=preset, rho=rho, mode=mode, factor=spec['key'], level=tag, infeasible=0,
                f1_base=base['f1'], f1=r['f1'], f2_base=base['f2'], f2=r['f2'], gross_base=base['gross'],
                pct_f1=100 * (r['f1'] - base['f1']) / base['f1'] if abs(base['f1']) > 1e-9 else np.nan,
                pct_f1_gross=100 * (r['f1'] - base['f1']) / base['gross'] if base['gross'] > 1e-9 else np.nan,
                pct_f2=100 * (r['f2'] - base['f2']) / base['f2'] if abs(base['f2']) > 1e-9 else np.nan,
                tech_base=base['tech'], tech=r['tech'], rho_proc=r['rho_proc']))
    return rows


def job_design_sweep(args):
    """Scenario sweep of one DESIGN factor over a grid of levels (one at a time, other factors at base).
    (preset, rho, mode, gb, k_ref, factor, levels) -> rows with f1, f2, gross cost, technology and processed share."""
    preset, rho, mode, gb, k_ref, factor, levels = args
    spec = next(s for s in DESIGN_SPECS if s['key'] == factor)
    d0 = load_region(preset)
    rows = []
    for lv in levels:
        r = _tornado_point(spec['apply'](d0, lv), rho, mode, gb, k_ref)
        base = dict(preset=preset, rho=rho, mode=mode, k=k_ref, factor=factor, level=lv)
        if r is None:
            rows.append(dict(base, infeasible=1))
        else:
            rows.append(dict(base, infeasible=0, f1=r['f1'], f2=r['f2'], gross=r['gross'], tech=r['tech'],
                             rho_proc=r['rho_proc']))
    return rows


LFP_FEES = [-2000, -1500, -1200, -1100, -1000, -950, -930, -900, -500, 0]   # USD/t; -2000 = base case


def _first_chemistry(packs, available, required):
    """Chemistry that is used up first: the one whose packs cover the available supply or the whole requirement."""
    tol = 1e-3 * required
    full = [a for a in packs if packs[a] >= min(available[a], required) - tol]
    return 'mixed' if not full else (full[0] if len(full) == 1 else 'both')


def job_lfp_fee(args):
    """Cost optimum (k = 0) for one LFP battery fee, with all other data of the base case:
    (preset, rho, mode, fee in USD/t) -> row. first_chem compares the packs processed with the supply of the whole
    system. The *_gap0 columns and first_chem_open_CC (supply of the open centres only) come from min f1 solved with
    a relative MIP gap of 0, because mixed streams differ little in cost near the fee at which the order changes."""
    global MIP_GAP
    preset, rho, mode, fee = args
    d0 = load_region(preset)
    d = scale_fee(d0, 'LFP', fee / d0['Fee']['LFP'])
    r = solve_rho(d, rho, mode, num_points=1, tag='fee_lfp')[0][0]          # k = 0
    old, MIP_GAP = MIP_GAP, 0.0
    try:
        f1_0, r0 = min_f1(d, rho, mode)
    finally:
        MIP_GAP = old

    def packs(x):
        return {a: sum(x[f't_{a}_{j}'] for j in d['J']) / d['M'][a] for a in d['A']}
    n, n0 = packs(r), packs(r0)
    supply = {a: sum(d['psi'][a, i] for i in d['I']) for a in d['A']}
    supply_open = {a: r0['n_CC_open'] * d['psi'][a, d['I'][0]] for a in d['A']}      # all centres are identical
    need = rho * sum(supply.values())
    return dict(preset=preset, rho=rho, mode=mode, k=0, fee_LFP=fee, f1=r['f1'], tech=r['tech_config'],
                packs_NCM=n['NCM'], packs_LFP=n['LFP'], pct_packs_NCM=100 * n['NCM'] / sum(n.values()),
                n_CC_open=r['n_CC_open'], first_chem=_first_chemistry(n, supply, need),
                f1_gap0=f1_0, tech_gap0=r0['tech_config'], n_CC_gap0=r0['n_CC_open'],
                first_chem_open_CC=_first_chemistry(n0, supply_open, sum(n0.values())))


FIXED_COSTS = ['ACC_Hydro', 'FCOP_Hydro', 'ACC_Pyro', 'FCOP_Pyro']


def job_fixed_cost(args):
    """Cost optimum (k = 0) with one fixed cost multiplied by a factor and all other data of the base case:
    (preset, rho, mode, parameter or 'base', factor) -> row. f1_Hydro_only and f1_Pyro_only are the lowest f1 with
    the other plant closed. Solved with a relative MIP gap of 0, because the two routes can differ little in cost."""
    global MIP_GAP
    preset, rho, mode, par, factor = args
    d = load_region(preset)
    if par != 'base':
        key, tech = par.split('_')
        d = scale_tech(d, key, tech, factor)

    def only(tech):
        m, f1, _ = build_model(d, rho=rho, mode=mode)
        for j in d['J']:
            if j != tech:
                m._y[j].UB = 0
        m.setObjective(f1, GRB.MINIMIZE)
        m.optimize()
        val = f1.getValue() if _is_ok(m.status) else np.nan
        m.dispose()
        return val
    old, MIP_GAP = MIP_GAP, 0.0
    try:
        f1_min, r = min_f1(d, rho, mode)
        hydro, pyro = only('Hydro'), only('Pyro')
    finally:
        MIP_GAP = old
    return dict(preset=preset, rho=rho, mode=mode, k=0, parameter=par, factor=factor, f1=f1_min, tech=r['tech_config'],
                f1_Hydro_only=hydro, f1_Pyro_only=pyro, d_Pyro_minus_Hydro=pyro - hydro)


# Normalisation references of f2 compared in the SM (Table S15, columns A-D)
NORMALIZATIONS = {'payoff': 'A: payoff table (used in the paper)',
                  'paper': 'B: lowest value of each impact and its value at the cost optimum (version 1.1.0)',
                  'common': 'C: lowest and highest value over all targets of the base case',
                  'costopt': 'D: zero and the value at the cost optimum'}


def _taus(d, rho, mode, target, f1_bound=None):
    """(impacts, f1) of the solution that minimises f1 (target 'f1') or one impact, with an optional cost bound."""
    m, f1, tau = build_model(d, rho=rho, mode=mode, f1_bound=f1_bound)
    m.setObjective(f1 if target == 'f1' else tau[target], GRB.MINIMIZE)
    m.optimize()
    if not _is_ok(m.status):
        m.dispose()
        raise RuntimeError(f"normalisation references: min {target} not solved ({d['preset']}, rho = {rho})")
    out = {e: tau[e].X for e in d['E']}, f1.getValue()
    m.dispose()
    return out


def normalization_references(d, rho, mode, norm, gb):
    """(bounds, weights) of one alternative of NORMALIZATIONS; gb = global bounds of the base case (add_global_f2).
    With 'paper', an impact whose two references coincide is left out of f2 (weight 0), as in version 1.1.0."""
    w = dict(BASE_WEIGHTS)
    if norm == 'payoff':
        return tau_bounds_for_rho(d, rho, mode), w
    if norm == 'common':
        return {e: dict(gb[e]) for e in d['E']}, w
    ref, f1_min = _taus(d, rho, mode, 'f1')
    if norm == 'costopt':
        return {e: {'min': 0.0, 'max': ref[e]} for e in d['E']}, w
    b = {e: {'min': _taus(d, rho, mode, e)[0][e], 'max': _taus(d, rho, mode, e, f1_min + F1_SLACK)[0][e]} for e in d['E']}
    for e in d['E']:
        if abs(b[e]['max'] - b[e]['min']) < EPS:
            b[e], w[e] = {'min': 0.0, 'max': 1.0}, 0.0
    return b, w


def job_normalization(args):
    """Pareto front of the base case with one normalisation of f2: (norm, preset, rho, mode, gb) -> records."""
    norm, preset, rho, mode, gb = args
    d = load_region(preset)
    bounds, weights = normalization_references(d, rho, mode, norm, gb)
    return [dict(r, norm=norm) for r in solve_rho(d, rho, mode, weights=weights, tag='normalization', bounds=bounds)[0]]


def _morris_eval(d, rho, mode, bounds):
    """Cost priority (min f1) and environmental priority (min f2) for one sample. `bounds` are the payoff-table
    references of the base case for this region and rho, the same for all samples."""
    out = {}
    # cost priority
    m, f1, tau = build_model(d, rho=rho, mode=mode)
    m.setObjective(f1, GRB.MINIMIZE)
    m.optimize()
    if _is_ok(m.status):
        k = extract_kpis(m, d, f1)
        out.update(f1=f1.getValue(), rho_proc_cost=k['rho_proc_count'], crit_per_t_cost=k['crit_rec_per_t'])
    else:
        out.update(f1=np.nan, rho_proc_cost=np.nan, crit_per_t_cost=np.nan)
    m.dispose()
    # environmental priority
    m, f1, tau = build_model(d, rho=rho, mode=mode)
    m.setObjective(quicksum(_f2_terms(d, tau, bounds, BASE_WEIGHTS, rho)), GRB.MINIMIZE)
    m.optimize()
    if _is_ok(m.status):
        k = extract_kpis(m, d, f1)
        mp = k['mass_proc_t']
        out['frac_pyro'] = (k['t_NCM_Pyro'] + k['t_LFP_Pyro']) / mp if mp > 1e-9 else 0.0
        for e in d['E']:
            out[f'tau_{e}'] = tau[e].X
    else:
        out['frac_pyro'] = np.nan
        for e in d['E']:
            out[f'tau_{e}'] = np.nan
    m.dispose()
    return out


def job_morris(args):
    """Morris elementary effects over the EMPIRICAL factors.
    (preset, rho, mode, N, num_levels, seed) -> (df with mu* and sigma per output, raw samples)."""
    from SALib.analyze.morris import analyze as morris_analyze
    from SALib.sample.morris import sample as morris_sample
    preset, rho, mode, N, levels, seed = args
    d0 = load_region(preset)
    bounds = tau_bounds_for_rho(d0, rho, mode)          # base case, fixed for all samples
    Xs = morris_sample(MORRIS_PROBLEM, N=N, num_levels=levels, seed=seed)
    res = [_morris_eval(apply_factor_vector(d0, v), rho, mode, bounds) for v in Xs]
    Y = pd.DataFrame(res)
    frames = []
    for col in Y.columns:
        y = Y[col].to_numpy(dtype=float)
        if np.isnan(y).any():
            y = np.where(np.isnan(y), np.nanmean(y), y)   # infeasible samples: counted in n_nan_samples
        Si = morris_analyze(MORRIS_PROBLEM, Xs, y, num_levels=levels, print_to_console=False)
        frames.append(pd.DataFrame({'factor': Si['names'], f'mu_star_{col}': Si['mu_star'],
                                    f'sigma_{col}': Si['sigma'], f'mu_star_conf_{col}': Si['mu_star_conf']}))
    df = frames[0]
    for f in frames[1:]:
        df = df.merge(f, on='factor')
    df.insert(0, 'preset', preset)
    df.insert(1, 'rho', rho)
    df.insert(2, 'mode', mode)
    df['n_nan_samples'] = int(Y.isna().any(axis=1).sum())
    samples = pd.DataFrame(Xs, columns=MORRIS_PROBLEM['names'])
    samples = pd.concat([samples, Y], axis=1)
    samples.insert(0, 'preset', preset)
    samples.insert(1, 'rho', rho)
    samples.insert(2, 'mode', mode)
    return df, samples


def weight_scheme(indicators, level, impacts=IMPACTS):
    others = [e for e in impacts if e not in indicators]
    res = (1 - len(indicators) * level) / len(others) if others else 0.0
    w = {e: level for e in indicators}
    w.update({e: res for e in others})
    return w


def job_weights(args):
    """(preset, mode) -> rho* = first rho at which Pyro enters the pure environmental-priority solution, per weighting scheme."""
    preset, mode = args
    d = load_region(preset)
    bounds = {}
    for r in RHO_LIST:
        if r > 0 and min_f1(d, r, mode)[0] is not None:       # nothing is processed at rho = 0
            bounds[r] = tau_bounds_for_rho(d, r, mode)
    schemes = [(f'{e} @ {lv:.0%}', weight_scheme([e], lv)) for e in IMPACTS for lv in (0.2, 0.4, 0.6, 0.8)]
    schemes += [(f'CO2+Energy @ {lv:.0%} each', weight_scheme(['CO2', 'Energy'], lv)) for lv in (0.3, 0.4)]
    rows = []
    for name, w in schemes:
        rho_star = None
        for r in RHO_LIST:
            if r not in bounds:
                continue
            m, f1, tau = build_model(d, rho=r, mode=mode)
            m.setObjective(quicksum(_f2_terms(d, tau, bounds[r], w, r)), GRB.MINIMIZE)
            m.optimize()
            if _is_ok(m.status):
                pm = sum(m._X[a, i, 'Pyro'].X * d['M'][a] for a in d['A'] for i in d['I'])
                m.dispose()
                if pm > 1e-6:
                    rho_star = r
                    break
            else:
                m.dispose()
        rows.append(dict(preset=preset, mode=mode, scheme=name, rho_star=rho_star))
    return rows


def weight_schemes():
    """Equal weights plus the alternative schemes of job_weights."""
    s = [('Equal weights (20% each)', BASE_WEIGHTS)]
    s += [(f'{e} @ {lv:.0%}', weight_scheme([e], lv)) for e in IMPACTS for lv in (0.2, 0.4, 0.6, 0.8)]
    s += [(f'CO2+Energy @ {lv:.0%} each', weight_scheme(['CO2', 'Energy'], lv)) for lv in (0.3, 0.4)]
    return s


def job_weights_detail(args):
    """(preset, mode) -> environmental-priority solution (min f2, no cost cap; the cheapest one if several
    minimise f2, min_f2_least_cost) for each weighting scheme and rho: technology, processed NCM share, f1 and f2 (f2 with the scheme's weights and the local bounds of that rho)."""
    preset, mode = args
    d = load_region(preset)
    rows = []
    for r in RHO_LIST:
        f1_lo, _ = min_f1(d, r, mode)
        if f1_lo is None or r == 0:
            continue
        b = tau_bounds_for_rho(d, r, mode)
        for name, w in weight_schemes():
            sol = min_f2_least_cost(d, r, mode, b, w)
            if sol is None:
                continue
            m, f1, f2 = sol
            k = extract_kpis(m, d, f1)
            rows.append(dict(preset=preset, mode=mode, scheme=name, rho=r, tech_config=k['tech_config'],
                             share_proc_NCM=k['share_proc_NCM'], f1=f1.getValue(), f2=f2.getValue(), f1_min=f1_lo))
            m.dispose()
    return rows


# Technology-switching rule: net cost per LIB-pack and threshold target
def unit_net_cost(d, a, i, j):
    """Net cost per pack of stream (a, i) processed in j, selling at the consumption point with the highest margin."""
    M = d['M'][a]
    c = M * (d['CTC'] * d['DC'][i, j] + d['CR'][a, j] + d['Fee'][a] + d['C_pack'])
    for k in d['K']:
        y = M * d['n'][k, j, a] * d['Theta'][k, a]
        if y <= 0:
            continue
        margin = max(d['P'][k, j, l] - d['CTP'] * d['DP'][j, l] for l in d['L'])
        c -= y * margin
    return c


def closed_form_thresholds(d, mode='eq'):
    """Thresholds computable a priori: for each technology j, the share (in the basis of Eq. 5) of the
    chemistry with the lowest unit net cost. With one technology and a target below this threshold
    only that chemistry is processed; above it, the second chemistry enters."""
    A, I, J, M = d['A'], d['I'], d['J'], d['M']
    w = (lambda a: 1.0) if RHO_BASIS == 'count' else (lambda a: M[a])
    tot = sum(w(a) * d['psi'][a, i] for a in A for i in I)
    rows = []
    for j in J:
        c = {a: np.mean([unit_net_cost(d, a, i, j) / w(a) for i in I]) for a in A}
        first = min(c, key=c.get)
        share = sum(w(first) * d['psi'][first, i] for i in I) / tot
        rows.append(dict(preset=d['preset'], tech=j, cheapest_chem=first, threshold_rho=share,
                         **{f'unit_net_cost_{a}_USD_per_LIB': c[a] * (1 if RHO_BASIS == 'count' else 1) for a in A},
                         profitable=[a for a in A if c[a] < 0]))
    return pd.DataFrame(rows)


# Static tables (SM)
def element_balance(d):
    """Element balance per t of pack for each chemistry x technology (input to the flowsheets)."""
    rows = []
    for a in d['A']:
        tracked = sum(d['Theta'][k, a] for k in d['K'])
        for j in d['J']:
            for k in d['K']:
                th = d['Theta'][k, a]
                rec = d['n'][k, j, a] * th
                rows.append(dict(chem=a, tech=j, material=k, content_kg_per_t=1000 * th,
                                 recovered_kg_per_t=1000 * rec, not_recovered_kg_per_t=1000 * (th - rec),
                                 recovery=d['n'][k, j, a] if th > 0 else np.nan,
                                 price_USD_per_kg=d['P'][k, j, d['L'][0]] / 1000,
                                 revenue_USD_per_t=rec * d['P'][k, j, d['L'][0]]))
            rows.append(dict(chem=a, tech=j, material='Other (outside tracked inventory)',
                             content_kg_per_t=1000 * (1 - tracked), recovered_kg_per_t=0.0,
                             not_recovered_kg_per_t=1000 * (1 - tracked), recovery=np.nan,
                             price_USD_per_kg=np.nan, revenue_USD_per_t=0.0))
    return pd.DataFrame(rows)


def eu_recovery_table(d):
    """Model material recovery vs Regulation (EU) 2023/1542, per chemistry x technology."""
    rows = []
    for a in d['A']:
        for j in d['J']:
            r = dict(chem=a, tech=j)
            for k in ('Co', 'Ni', 'Cu', 'Li'):
                r[f'eta_{k}'] = d['n'][k, j, a] if d['Theta'][k, a] > 0 else np.nan
            rec_all = sum(d['n'][k, j, a] * d['Theta'][k, a] for k in d['K'])
            r['recycling_eff_tracked'] = rec_all
            for yr, tg in EU_MATERIAL_TARGETS.items():
                ok = [r[f'eta_{k}'] >= v - 1e-9 for k, v in tg.items() if not np.isnan(r[f'eta_{k}'])]
                r[f'meets_material_{yr}'] = all(ok)
                r[f'fails_{yr}'] = ','.join(k for k, v in tg.items()
                                            if not np.isnan(r[f'eta_{k}']) and r[f'eta_{k}'] < v - 1e-9)
            for yr, tg in EU_RE_TARGETS.items():
                r[f'meets_RE_{yr}_tracked'] = rec_all >= tg
            rows.append(r)
    return pd.DataFrame(rows)


def cost_parameter_table(d):
    """Breakdown of cost parameters per technology."""
    rows = []
    for j in d['J']:
        rows.append(dict(preset=d['preset'], tech=j, item='ACC (annualized capital, 10 %, 10 yr)', USD_per_yr=d['ACC'][j]))
        rows.append(dict(preset=d['preset'], tech=j, item='FCOP (labor, maintenance, insurance, overhead)', USD_per_yr=d['FCOP'][j]))
        rows.append(dict(preset=d['preset'], tech=j, item='C_F = ACC + FCOP', USD_per_yr=d['ACC'][j] + d['FCOP'][j]))
        for a in d['A']:
            rows.append(dict(preset=d['preset'], tech=j, item=f'C_R {a} (VCOP, USD/t pack)', USD_per_t=d['CR'][a, j]))
    for a in d['A']:
        rows.append(dict(preset=d['preset'], tech='-', item=f'Battery fee {a} (USD/t pack)', USD_per_t=d['Fee'][a]))
    rows.append(dict(preset=d['preset'], tech='-', item='Hazmat packaging (USD/t)', USD_per_t=d['C_pack']))
    rows.append(dict(preset=d['preset'], tech='-', item='CC operating cost (USD/yr per CC)', USD_per_yr=d['CC']))
    df = pd.DataFrame(rows)
    det = d.get('cf_detail')
    if det:
        for s, v in det['raw'].items():
            for kk, val in v.items():
                df.loc[len(df)] = dict(preset=d['preset'], tech=s, item=f'EverBatt {kk}', USD_per_yr=val)
    return df


# Full pack composition (SM)
_MW = {'Li': 6.941, 'Fe': 55.845, 'P': 30.974, 'O': 15.999, 'Ni': 58.693, 'Mn': 54.938, 'Co': 58.933}
_ELEMENTAL_DUP = {'Li', 'Co', 'Ni', 'Mn', 'F'}   # in feed_pack these are elemental breakdowns of other components


def pack_composition(preset='US', variant='NCM811'):
    """Full bill of materials of the end-of-life pack (EverBatt 2023, 'feed_pack'), by component and element.
    Fe and P of LFP are obtained from LiFePO4 stoichiometry. Mass fractions of pack."""
    if not RAW_JSON.exists():
        raise FileNotFoundError(RAW_JSON)
    R = json.load(open(RAW_JSON, encoding='utf-8'))
    loc = _LOC[preset]
    rows = []
    for chem, key in [(variant, f'single|{_VAR_KEY[variant]}|{loc}'), ('LFP', f'single|LFP|{loc}')]:
        fp = R[key]['feed_pack']
        comp = {k: v for k, v in fp.items() if k not in _ELEMENTAL_DUP and v > 0}
        for k, v in comp.items():
            rows.append(dict(chem=chem, level='component', item=k.replace('NMC(', 'NCM').replace(')', '') if k.startswith('NMC(') else k,
                             mass_frac=v))
        rows.append(dict(chem=chem, level='component', item='Other pack components (not itemized in EverBatt)',
                         mass_frac=max(0.0, 1 - sum(comp.values()))))
        for el in ('Li', 'Co', 'Ni', 'Mn', 'F'):
            if fp.get(el, 0) > 0:
                rows.append(dict(chem=chem, level='element', item=el, mass_frac=fp[el]))
        if fp.get('LFP', 0) > 0:
            mw = _MW['Li'] + _MW['Fe'] + _MW['P'] + 4 * _MW['O']
            rows.append(dict(chem=chem, level='element', item='Fe (from LiFePO4)', mass_frac=fp['LFP'] * _MW['Fe'] / mw))
            rows.append(dict(chem=chem, level='element', item='P (from LiFePO4)', mass_frac=fp['LFP'] * _MW['P'] / mw))
    df = pd.DataFrame(rows)
    df['kg_per_t_pack'] = 1000 * df['mass_frac']
    df.insert(0, 'preset', preset)
    return df


# Material left available (not recovered within the EverBatt 2023 boundaries)
LFP_CATHODE_PRICE = 10.0       # USD/kg, EverBatt 2023 'Value of recycled materials' (product of the direct route)
EB_PRICE = {'Plastics': 0.20, 'Electrolyte: solvents': 0.15}   # USD/kg, EverBatt 2023 (CM Rec Par. 1.4)
_MW_FEPO4 = _MW['Fe'] + _MW['P'] + 4 * _MW['O']
_MW_LFP = _MW['Li'] + _MW_FEPO4

# Fate according to EverBatt 2023 'Fate of feed materials' (Preproc. Par. 1.7; CM Rec Par. 1.8)
FATE = {
    'Pyro': {'Li': 'slag', 'Co': 'slag (losses)', 'Ni': 'slag (losses)', 'Mn': 'slag', 'Cu': 'slag (losses)',
             'Al': 'slag / landfill', 'Steel': 'slag', 'Graphite': 'burned for energy',
             'FePO4': 'slag', 'Plastics': 'burned for energy', 'Electrolyte: solvents': 'burned for energy'},
    'Hydro': {'Li': 'process losses (solid waste / wastewater)', 'Co': 'process losses', 'Ni': 'process losses',
              'Mn': 'process losses', 'Cu': 'pre-treatment losses / landfill', 'Al': 'pre-treatment losses / landfill',
              'Steel': 'pre-treatment losses', 'Graphite': 'process losses', 'FePO4': 'solid waste',
              'Plastics': 'burned for energy (pre-treatment)', 'Electrolyte: solvents': 'burned for energy (pre-treatment)'},
}
for _j, _f in (('Pyro', {'Carbon black': 'burned for energy', 'Binder: PVDF': 'burned for energy',
                         'Binder: anode': 'burned for energy', 'Electrolyte: LiPF6': 'burned / flue dust'}),
               ('Hydro', {'Carbon black': 'black mass, no product (EverBatt)', 'Binder: PVDF': 'burned (pre-treatment)',
                          'Binder: anode': 'burned (pre-treatment)', 'Electrolyte: LiPF6': 'burned (pre-treatment)'})):
    FATE[_j].update(_f)


def available_material(preset='US', variant='NCM811'):
    """Content, recovered and available (not recovered) material per chemistry x technology, in kg and USD per t of pack.
    Recovery = eta * theta of the model (identical to EverBatt 2023). Valuation:
      * Li, Co, Ni, Mn, Cu, Al, steel, graphite: prices in product_prices.csv;
      * Fe+P of LFP (as FePO4): EverBatt LFP cathode value (10 USD/kg) minus the value of its Li
        (Li is counted in its own line, so there is no double counting);
      * plastics and electrolyte solvents: EverBatt 2023 prices.
    Carbon black, binders and LiPF6 have no price in EverBatt and are listed with zero value."""
    d = load_region(preset, variant)
    R = json.load(open(RAW_JSON, encoding='utf-8'))
    loc = _LOC[preset]
    L0 = d['L'][0]
    rows = []
    for chem, a, key in [(variant, 'NCM', f'single|{_VAR_KEY[variant]}|{loc}'), ('LFP', 'LFP', f'single|LFP|{loc}')]:
        fp = R[key]['feed_pack']
        for j in d['J']:
            def add(item, content, rec, price, note=''):
                avail = max(content - rec, 0.0)
                rows.append(dict(preset=preset, chem=chem, tech=j, item=item, content_kg_t=1000 * content,
                                 recovered_kg_t=1000 * rec, available_kg_t=1000 * avail,
                                 fate=FATE[j].get(item, 'not tracked') if avail > 1e-9 else '-',
                                 price_USD_kg=price, value_recovered_USD_t=1000 * rec * price,
                                 value_available_USD_t=1000 * avail * price, note=note))
            for k in d['K']:
                th = d['Theta'][k, a]
                if th <= 0:
                    continue
                add(k, th, d['n'][k, j, a] * th, d['P'][k, j, L0] / 1000)
            if fp.get('LFP', 0) > 0:
                m = fp['LFP']
                li_in = m * _MW['Li'] / _MW_LFP
                price = max(0.0, (LFP_CATHODE_PRICE * m - li_in * d['P']['Li', j, L0] / 1000) / (m - li_in))
                add('FePO4', m - li_in, 0.0, price,
                    'Fe+P of LiFePO4; EverBatt LFP cathode value (10 USD/kg) net of its Li')
            for item in ('Plastics', 'Electrolyte: solvents'):
                if fp.get(item, 0) > 0:
                    add(item, fp[item], 0.0, EB_PRICE[item], 'EverBatt 2023 price')
            for item in ('Carbon black', 'Binder: PVDF', 'Binder: anode', 'Electrolyte: LiPF6'):
                if fp.get(item, 0) > 0:
                    add(item, fp[item], 0.0, 0.0, 'no price in EverBatt')
    df = pd.DataFrame(rows)
    tot = df.groupby(['chem', 'tech'])[['value_recovered_USD_t', 'value_available_USD_t']].transform('sum')
    df['share_of_available_value'] = df['value_available_USD_t'] / tot['value_available_USD_t'].where(tot['value_available_USD_t'] > 0)
    df['high_value'] = (df['value_available_USD_t'] >= 100) | (df['share_of_available_value'] >= 0.10)
    return df.sort_values(['chem', 'tech', 'value_available_USD_t'], ascending=[True, True, False]).reset_index(drop=True)


# EverBatt 2023 cost breakdown
_VC = ['Raw Materials', 'Utilities', 'Consumerables', 'Effluent disposal', 'Packaging and shipping']
_FC = ['Operating labor', 'Supervision and management', 'Direct salary overhead', 'Maintenance',
       'Property taxes and insurance', 'Rent of land and/or buildings', 'General plant overhead', 'R&D costs',
       'Selling and marketing costs', 'General and administrative (G&A) costs', 'Allocated environmental charges',
       'Running license fees and royalty payments', 'Interest on working capital']


def _item(block, name):
    for k, v in block.items():
        if k.split('|', 1)[1].strip().startswith(name):
            return v
    return 0.0


def cost_breakdown_table(throughput_t=4000.0):
    """Breakdown of VCOP, FCOP and ACC per region x chemistry x technology (single-chemistry runs, 4,000 t pack/yr).
    Hydro = pre-processing + recovery plant (as in the model). USD per t of pack."""
    R = json.load(open(COST_JSON, encoding='utf-8'))
    rows = []
    for key, d in R.items():
        kind, chem, loc = key.split('|')
        if kind != 'single':
            continue
        for tech, blocks in (('Pyro', [d['pyro_cm']]), ('Hydro', [d['pre'], d['hydro_cm']])):
            r = dict(region={'U.S.': 'US'}.get(loc, loc), chem=chem.replace('NMC(', 'NCM').replace(')', ''), tech=tech)
            for name in _VC:
                r[f'VCOP: {name.replace("Consumerables", "Consumables")}'] = sum(_item(b, name) for b in blocks) / throughput_t
            r['VCOP total (USD/t) = C_R'] = sum(_item(b, 'A. Variable costs') for b in blocks) / throughput_t
            for name in _FC:
                r[f'FCOP: {name}'] = sum(_item(b, name) for b in blocks) / throughput_t
            r['FCOP total (USD/t)'] = sum(_item(b, 'B. Fixed costs') for b in blocks) / throughput_t
            r['ACC (USD/t)'] = sum(_item(b, 'V. Annualized Capital') for b in blocks) / throughput_t
            r['Total cost of production (USD/t)'] = sum(_item(b, 'VI. Total Cost') for b in blocks) / throughput_t
            rows.append(r)
    return pd.DataFrame(rows)


# EverBatt settings used
def everbatt_settings_table():
    rows = [
        ('Model version', 'EverBatt 2023 (Argonne National Laboratory); all costs, recoveries and environmental factors from the same release'),
        ('Feedstock', 'End-of-life battery packs (EverBatt "End-of-life battery: pack"); all masses on a pack basis'),
        ('Chemistries', 'NCM811 (base), NCM622 and NCM111 (scenarios), LFP; EverBatt default compositions'),
        ('Plant scale', '4,000 t pack/yr per technology (EverBatt throughput); 24 h/d (20 h processing), 320 d/yr'),
        ('Pyrometallurgical route (generic pyro)', 'Hopper, conveyors, smelter, gas treatment, granulator, leaching tank, solvent extraction (x3), '
         'electrowinning, water treatment. Products: Cu metal, Co2+ and Ni2+ compounds. Li, Mn, Al, Fe, P to slag; organics burned'),
        ('Hydrometallurgical route (pre-treatment + generic hydro)', 'Pre-treatment: hopper, crusher, vibrating screen, heat-treatment furnace, cyclone, '
         'eddy-current separator, air classifier, gas treatment (products: black mass, Al, Cu, steel). Recovery plant: leaching, mixing, filter press, '
         'solvent extraction (x3), evaporator, precipitation, centrifuge, dryer, water treatment (products: crude Li2CO3, Co2+/Ni2+/Mn2+ compounds, graphite)'),
        ('Excluded EverBatt options', 'Direct recycling route; lithium recovery from slag (optional unit in EverBatt, not active by default)'),
        ('Geography', 'EverBatt location presets U.S., China, Korea (regional electricity mix, labour and capital factors)'),
        ('Cost basis', 'Dollar year 2022 (set in "CM Rec Par." C7); 10 % interest rate for CapEx amortization ("CM Rec Par." C9, EverBatt default); 10-yr plant life ("CM Rec Par." BC23/CC23 and "Preproc. Par." AC12, EverBatt default); ACC = annualized capital; FCOP = labour, maintenance, '
         'insurance, overhead; VCOP = reagents, utilities, consumables, effluent disposal, packaging'),
        ('Environmental basis', 'EverBatt 2023 output per kg feedstock processed (energy, water, CO2, NOx, SOx); no allocation to co-products'),
        ('Product valuation', 'Li as crude Li2CO3 (50 % of battery-grade price); Co, Ni, Mn as salts in product; Cu metal / Cu scrap; Al and steel scrap; graphite'),
    ]
    return pd.DataFrame(rows, columns=['Setting', 'Value used in this study'])
