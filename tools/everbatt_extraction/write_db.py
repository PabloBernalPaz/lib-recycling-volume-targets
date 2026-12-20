"""Write the region parameter tables built by build_db.py to Excel workbooks (DataBase_<region>_EB2023.xlsx).
The same values are stored as CSV in data/regions/, which is what the model reads.
"""
import json, sys
sys.path.insert(0,"/tmp/scripts")
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter
import build_db as B
D=json.load(open("/tmp/eb/db_params.json"))
DC=[("C1",31),("C2",39),("C3",39),("C4",43),("C5",46),("C6",48)]; DP=[("P1",26),("P2",39)]
H=Font(bold=True,color="FFFFFF"); HF=PatternFill("solid",fgColor="305496")
def sheet(wb,name,header,rows,widths=None):
    ws=wb.create_sheet(name); ws.append(header)
    for c in ws[1]: c.font=H; c.fill=HF
    for r in rows: ws.append(list(r))
    for i,h in enumerate(header,1): ws.column_dimensions[get_column_letter(i)].width=(widths or {}).get(i,max(12,min(60,len(str(h))+4)))
    ws.freeze_panes="A2"; return ws
for reg in ["US","China","Korea"]:
    wb=Workbook(); wb.remove(wb.active)
    b=D[f"{reg}|NMC(811)"]
    sheet(wb,"ReadMe",["Note"],[[f"DataBase {reg}: parameters from EverBatt 2023 (Argonne National Laboratory), end-of-life packs, 4,000 t/yr, USD 2022, current selling prices (Dec 2026)."],
        ["Base case: NMC811 + LFP, 50/50 by mass (3,600 t/yr in total; 300 t/yr of each chemistry per CC)."],
        ["NMC622 / NMC111 variants in sheets Variant_NMC622 / Variant_NMC111 (scenario analysis only)."],
        ["Battery fee: + = the recycler pays; - = the recycler is paid (gate fee). Charged separately from CR, which excludes the battery cost."],
        ["Prices: Li in USD per kg of contained Li (crude Li2CO3 9.875 USD/kg / 0.18786). Cu by technology: Pyro = Cu metal, Hydro = Cu scrap from pre-processing."]],{1:140})
    sheet(wb,"RegionParameters",["Parameter","Value","Unit","Source"],[(p[0],p[1],p[2],p[3]) for p in b["P"]],{1:16,2:16,3:16,4:120})
    sheet(wb,"BatterySupply",["Centre","NMC","LFP"],[(c,b["psi"][0],b["psi"][1]) for c,_ in DC])
    sheet(wb,"MaterialFraction",["Material","NMC","LFP"],[(k,b["theta"]["NMC"][k],b["theta"]["LFP"][k]) for k in B.MATS])
    for a in ["NMC","LFP"]:
        sheet(wb,f"Recovery{a}",["Material","Pyro","Hydro"],[(k,b["eta"][a]["Pyro"][k],b["eta"][a]["Hydro"][k]) for k in B.MATS])
        imp=b["imp"][a]; cats=list(imp["Pyro"].keys())
        sheet(wb,f"Impacts{a}",["Impact [unit]","Pyro","Hydro"],[(c,imp["Pyro"][c],imp["Hydro"][c]) for c in cats],{1:22})
    sheet(wb,"ProductPrices",["Material","Pyro [USD/kg]","Hydro [USD/kg]","Commercial form / source"],
          [(k,B.prices_by_tech[k][0],B.prices_by_tech[k][1],src) for k,src in [
            ("Li","Crude Li2CO3 = 50% of battery grade (EverBatt ratio 8.57/17.14); battery grade 19,750 USD/t (Benchmark, 2 Sep 2026); per kg of Li"),
            ("Co","Co2+ in product valued at the Co price (EverBatt); 56,290 USD/t (May 2026)"),
            ("Ni","Ni2+ in product valued at the Ni price (EverBatt); LME 3M 16,750-17,200 USD/t (Aug 2026)"),
            ("Mn","Mn2+ in salt; MnSO4.H2O 1.05 USD/kg / 0.325 kg Mn per kg"),
            ("Cu","Pyro: Cu metal = LME 2026 13,395 USD/t; Hydro: Cu scrap = 96.5% of Cu metal (EverBatt ratio 7.11/7.37)"),
            ("Al","Al scrap: EverBatt default 1.117 USD/kg"),
            ("Steel","Steel scrap: EverBatt default"),("Graphite","Recovered graphite: EverBatt default")]],{4:110})
    sheet(wb,"CollectionCentres",["Centre","DC_Pyro [km]","DC_Hydro [km]"],[(c,d,d) for c,d in DC])
    sheet(wb,"ConsumptionPoints",["Consumption point","DP_Pyro [km]","DP_Hydro [km]"],[(c,d,d) for c,d in DP])
    for v in ["NMC(622)","NMC(111)"]:
        bv=D[f"{reg}|{v}"]; tag=v.replace("(","").replace(")","")
        rows=[(p[0],p[1],p[2]) for p in bv["P"] if p[0] in ("M_NMC","CF_Pyro","CF_Hydro","CC","CR_Pyro_NMC","CR_Hydro_NMC","Fee_NMC")]
        rows+=[(f"theta_{k}",bv["theta"]["NMC"][k],"-") for k in B.MATS]
        rows+=[(f"eta_{t}_{k}",bv["eta"]["NMC"][t][k],"-") for t in ["Pyro","Hydro"] for k in B.MATS]
        rows+=[(f"lambda_{t}_{c}",bv["imp"]["NMC"][t][c],"") for t in ["Pyro","Hydro"] for c in bv["imp"]["NMC"][t]]
        rows+=[("psi_NMC_per_CC",bv["psi"][0],"packs")]
        sheet(wb,f"Variant_{tag}",["Parameter","Value","Unit"],rows,{1:28})
    wb.save(f"/tmp/out/db/DataBase_{reg}_EB2023.xlsx")
print("ok")
