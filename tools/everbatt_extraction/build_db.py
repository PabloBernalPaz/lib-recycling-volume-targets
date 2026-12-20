"""Build the region parameter tables from the raw EverBatt 2023 runs (everbatt2023_runs_raw.json).

Paths refer to the original working environment; adjust them before use.
"""
import json, openpyxl, pandas as pd
R=json.load(open("/tmp/eb/eb2023_runs_v3.json"))
LOC={"US":"U.S.","China":"China","Korea":"Korea"}
MASS={"NMC(811)":0.449109,"NMC(622)":0.474065,"NMC(111)":0.496950,"LFP":0.600309}  # t/pack, EverBatt Man Par (400 cells x cell mass + pack components)
MW_LI2CO3, MW_LI = 73.89, 6.941
LI_PER_LI2CO3 = 2*MW_LI/MW_LI2CO3
PRICE = {  # USD/kg of product, as set in EverBatt Materials (user-defined = current market) or EverBatt default
 "Li2CO3_crude":9.875, "Co":56.29, "Ni":16.975, "Mn":3.23, "Cu_metal":13.395, "Cu_scrap":12.9315,
 "Al_scrap":1.1174777856, "Steel":0.3272, "Graphite":0.2}
MATS=["Li","Co","Ni","Mn","Cu","Al","Steel","Graphite"]
GEO={"US":{"equip":1.0,"haz":2.084,"nonhaz":1.99},"China":{"equip":0.61,"haz":0.25,"nonhaz":0.2},"Korea":{"equip":0.80,"haz":0.6,"nonhaz":0.5}}
PAYLOAD_ST=4.0  # short tons, EverBatt Col&Trans C36 (medium heavy-duty truck, selected), used for trips <=100 miles
ST_PER_T=1.10231; KM_PER_MI=1.609344; PACK_W=1.1; HAZ_PACKAGING=0.5888961368413423  # $/kg battery
EUR_USD_2022=1.0530
TOT_T=3600.0; N_CC=6

def recov(d):
    fp=d["feed_pack"]; bm=d["thru"]["hydro_cm"]/4000.0
    th={"Li":fp["Li"],"Co":fp["Co"],"Ni":fp["Ni"],"Mn":fp["Mn"],"Cu":fp["Copper"],"Al":fp["Aluminum"],"Steel":fp["Steel"],"Graphite":fp["Graphite"]}
    py=d["prod_pyro"]; hy=d["prod_hydro"]; pre=d["prod_pre"]
    rec_py={"Li":0.0,"Co":py.get("Co2+ in product",0),"Ni":py.get("Ni2+ in product",0),"Mn":0.0,"Cu":py.get("Copper metal",0),"Al":0.0,"Steel":0.0,"Graphite":0.0}
    rec_hy={"Li":hy.get("Lithium Carbonate (crude)",0)*LI_PER_LI2CO3*bm,"Co":hy.get("Co2+ in product",0)*bm,"Ni":hy.get("Ni2+ in product",0)*bm,
            "Mn":hy.get("Mn2+ in product",0)*bm,"Cu":pre.get("Copper",0),"Al":pre.get("Aluminum",0),"Steel":pre.get("Steel",0),"Graphite":hy.get("Graphite",0)*bm}
    eta=lambda rec: {k:(rec[k]/th[k] if th[k]>1e-9 else 0.0) for k in MATS}
    return th, eta(rec_py), eta(rec_hy), rec_py, rec_hy
def impacts(d):
    o={k.split("|")[1].strip():v for k,v in d["out"].items()}
    f=lambda key,t: o[key][t]
    res={}
    for t,J in [("Pyro","pyro"),("Hydro","hydro")]:
        res[t]={"Water [L/t]":f("Water use in gallon",J)*3.78541*1000,"CO2 [kg/t]":f("CO2",J),"GHG [kg CO2e/t]":f("GHGs",J),
                "Energy [MJ/t]":f("Total Energy",J)*1000,"NOx [g/t]":f("NOx",J)*1000,"SOx [g/t]":f("SOx",J)*1000}
    return res
prices_by_tech={"Li":(PRICE["Li2CO3_crude"]/LI_PER_LI2CO3,)*2,"Co":(PRICE["Co"],)*2,"Ni":(PRICE["Ni"],)*2,"Mn":(PRICE["Mn"],)*2,
  "Cu":(PRICE["Cu_metal"],PRICE["Cu_scrap"]),"Al":(PRICE["Al_scrap"],)*2,"Steel":(PRICE["Steel"],)*2,"Graphite":(PRICE["Graphite"],)*2}
def build(reg, nmc="NMC(811)"):
    L=LOC[reg]; s=R[f"single|{nmc}|{L}"]; f=R[f"single|LFP|{L}"]; mix=R[f"mix|{nmc}+LFP|{L}"]
    g=GEO[reg]
    CF_py=mix["pyro_cm"]["ACC"]+mix["pyro_cm"]["FCOP"]
    CF_hy=mix["hydro_cm"]["ACC"]+mix["hydro_cm"]["FCOP"]+mix["pre"]["ACC"]+mix["pre"]["FCOP"]
    CR=lambda d,t: (d["pyro_cm"]["VCOP"] if t=="Pyro" else d["hydro_cm"]["VCOP"]+d["pre"]["VCOP"])/4000.0
    ctc=g["haz"]/PAYLOAD_ST*ST_PER_T/KM_PER_MI*PACK_W
    ctp=g["nonhaz"]/PAYLOAD_ST*ST_PER_T/KM_PER_MI*PACK_W
    nmc_t=TOT_T/2/N_CC; lfp_t=TOT_T/2/N_CC
    packs=nmc_t/MASS[nmc]+lfp_t/MASS["LFP"]
    Ci=320000*packs/6250*EUR_USD_2022*g["equip"]
    P=[("M_NMC",MASS[nmc],"t/LIB","EverBatt 2023 'Man Par.' (BatPaC): 400 cells x cell mass + pack components (100 kWh)"),
       ("M_LFP",MASS["LFP"],"t/LIB","as above"),
       ("CTC",ctc,"USD/(t*km)",f"EverBatt 'Geographic Par.' medium-duty hazmat truck {g['haz']} USD/mile / payload 4 short tons ('Col&Trans Par.'!C36) x 1.1 packaging weight"),
       ("CTP",ctp,"USD/(t*km)",f"EverBatt 'Geographic Par.' medium-duty non-hazardous truck {g['nonhaz']} USD/mile / 4 short tons x 1.1"),
       ("C_pack",HAZ_PACKAGING*1000,"USD/t pack","EverBatt 'Col&Trans Par.'!F50 hazardous-goods packaging"),
       ("CF_Pyro",CF_py,"USD/yr","EverBatt 'CM Rec Par.' ACC (BC195) + fixed cost of production (BC193); 50/50 mass-mix run, 4,000 t/yr, USD 2022"),
       ("CF_Hydro",CF_hy,"USD/yr","EverBatt ACC + FCOP of the hydrometallurgical plant (CC195, CC193) + pre-processing ('Preproc. Par.' AC193, AC191)"),
       ("CC",Ci,"USD/yr",f"Rosenberg et al. (2023), Table 4: 320,000 EUR/yr per 6,250 packs, scaled linearly to {packs:.0f} packs per CC, x 1.053 USD/EUR (2022) x EverBatt equipment factor {g['equip']}"),
       ("Q",4000.0,"t/yr","EverBatt throughput; within the 2,500-10,000 t/yr plant sizes of Rosenberg et al. (2023)"),
       ("CR_Pyro_NMC",CR(s,"Pyro"),"USD/t pack","EverBatt VCOP of the pyrometallurgical plant (BD477) without battery cost / 4,000 t"),
       ("CR_Hydro_NMC",CR(s,"Hydro"),"USD/t pack","EverBatt VCOP of the hydrometallurgical plant (CD477) + pre-processing (AD443), without battery cost / 4,000 t"),
       ("CR_Pyro_LFP",CR(f,"Pyro"),"USD/t pack","as above"),("CR_Hydro_LFP",CR(f,"Hydro"),"USD/t pack","as above"),
       ("Fee_NMC",s["fee"]["stream1"]*1000,"USD/t pack","EverBatt 'Preproc. Par.'!C95: 30% of the contained Co+Ni value at current prices; + = the recycler pays"),
       ("Fee_LFP",f["fee"]["stream1"]*1000,"USD/t pack","EverBatt 'Preproc. Par.'!C95: -2 USD/kg (the recycler is paid)"),
       ("DollarYear",2022,"-","'CM Rec Par.'!C7")]
    th_n,epy_n,ehy_n,_,_=recov(s); th_f,epy_f,ehy_f,_,_=recov(f)
    return dict(P=P,psi=(nmc_t/MASS[nmc],lfp_t/MASS["LFP"]),theta={"NMC":th_n,"LFP":th_f},
                eta={"NMC":{"Pyro":epy_n,"Hydro":ehy_n},"LFP":{"Pyro":epy_f,"Hydro":ehy_f}},
                imp={"NMC":impacts(s),"LFP":impacts(f)})
if __name__=="__main__":
    out={}
    for reg in LOC:
        for nmc in ["NMC(811)","NMC(622)","NMC(111)"]:
            out[f"{reg}|{nmc}"]=build(reg,nmc)
    json.dump(out,open("/tmp/eb/db_params.json","w"),indent=1)
    b=out["US|NMC(811)"]
    for p in b["P"]: print(f"{p[0]:14s} {p[1]:14.4f} {p[2]}")
    print("psi per CC",b["psi"])
    for a in ["NMC","LFP"]:
        print(a,"theta",{k:round(v,4) for k,v in b["theta"][a].items()})
        for t in ["Pyro","Hydro"]: print("  eta",t,{k:round(v,3) for k,v in b["eta"][a][t].items()})
        print("  imp",{t:{k:round(v,1) for k,v in x.items()} for t,x in b["imp"][a].items()})
    for reg in ["China","Korea"]:
        print(reg,[(p[0],round(p[1],2)) for p in out[f"{reg}|NMC(811)"]["P"]][:14])
