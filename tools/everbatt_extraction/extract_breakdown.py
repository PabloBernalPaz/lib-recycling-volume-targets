"""Itemised VCOP, FCOP and ACC from EverBatt 2023 (same runs and settings as extract_everbatt.py)."""
import json
from uno_run import EB
eb = EB("/tmp/run/eb2023.xlsm")
G = eb.get
PR = {"D4": 56.29, "D5": 16.975, "D6": 3.23, "D93": 9.875, "D94": 16.975, "D95": 56.29, "D96": 3.23, "D102": 13.395,
      "D85": round(13.395 * 7.111619103599999 / 7.366517267999999, 4)}
for k, v in PR.items():
    eb.set("Materials", k, v)
eb.set("CM Rec Par.", "C7", 2022)
for c in ["C96", "D96"]:
    eb.set("Preproc. Par.", c, 0)

def block(sheet, lab, val, r0, r1):
    out = {}
    for r in range(r0, r1 + 1):
        a = G(sheet, f"{lab}{r}"); b = G(sheet, f"{val}{r}")
        if isinstance(a, str) and a.strip() and isinstance(b, float):
            out[f"{r}|{a.strip()}"] = b
    return out

def run(streams, loc):
    for i, r in enumerate([28, 29]):
        if i < len(streams):
            c, t = streams[i]; eb.set("Input", f"C{r}", c); eb.set("Input", f"D{r}", "End-of-life battery: pack"); eb.set("Input", f"F{r}", t)
        else:
            eb.set("Input", f"C{r}", ""); eb.set("Input", f"D{r}", ""); eb.set("Input", f"F{r}", "")
    eb.set("Input", "E33", loc); eb.calc(); eb.calc()
    return {"pyro_cm": block("CM Rec Par.", "BB", "BD", 476, 503),
            "hydro_cm": block("CM Rec Par.", "CB", "CD", 476, 503),
            "pre": block("Preproc. Par.", "AB", "AD", 442, 469),
            "check_VCOP": {"pyro": G("CM Rec Par.", "BC192"), "hydro": G("CM Rec Par.", "CC192"), "pre": G("Preproc. Par.", "AC190")},
            "thru": {"pyro": G("CM Rec Par.", "BC25"), "hydro_cm": G("CM Rec Par.", "CC25"), "pre": G("Preproc. Par.", "AC14")}}

R = {}
for loc in ["U.S.", "China", "Korea"]:
    for chem in ["NMC(811)", "NMC(622)", "NMC(111)", "LFP"]:
        R[f"single|{chem}|{loc}"] = run([(chem, 4000)], loc); print("single", chem, loc, flush=True)
    for nmc in ["NMC(811)", "NMC(622)", "NMC(111)"]:
        R[f"mix|{nmc}+LFP|{loc}"] = run([(nmc, 2000), ("LFP", 2000)], loc); print("mix", nmc, loc, flush=True)
json.dump(R, open("/tmp/eb/everbatt2023_cost_breakdown.json", "w"), indent=1)
