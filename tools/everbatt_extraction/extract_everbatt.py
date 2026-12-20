"""Run EverBatt 2023 for each chemistry (single and 50/50 mixes) and location preset, with the product prices
of the study, and write the raw outputs used by build_db.py (everbatt2023_runs_raw.json).
"""
import json, sys
from uno_run import EB
eb=EB("/tmp/run/eb2023.xlsm")
G=eb.get
PR={"D4":56.29,"D5":16.975,"D6":3.23,"D93":9.875,"D94":16.975,"D95":56.29,"D96":3.23,"D102":13.395,"D85":round(13.395*7.111619103599999/7.366517267999999,4)}
for k,v in PR.items(): eb.set("Materials",k,v)
eb.set("CM Rec Par.","C7",2022)
for c in ["C96","D96"]: eb.set("Preproc. Par.",c,0)
def pairs(sheet,lab,val,r0,r1):
    d={}
    for r in range(r0,r1+1):
        a=G(sheet,f"{lab}{r}"); b=G(sheet,f"{val}{r}")
        if isinstance(a,str) and a.strip() and a!="Select Output" and isinstance(b,float): d[a.strip()]=b
    return d
def costs(sheet,col,r0):
    keys=["TCI","FCI","WC","VCOP","FCOP","CashCOP","ACC","FeedCost","TotalPerKg"]
    return {k:G(sheet,f"{col}{r0+i}") for i,k in enumerate(keys)}
def run(streams,loc):
    for i,r in enumerate([28,29]):
        if i<len(streams):
            c,t=streams[i]; eb.set("Input",f"C{r}",c); eb.set("Input",f"D{r}","End-of-life battery: pack"); eb.set("Input",f"F{r}",t)
        else:
            eb.set("Input",f"C{r}",""); eb.set("Input",f"D{r}",""); eb.set("Input",f"F{r}","")
    eb.set("Input","E33",loc); eb.calc(); eb.calc()
    d={"streams":streams,"loc":loc,"C7":G("CM Rec Par.","C7")}
    d["pyro_cm"]=costs("CM Rec Par.","BC",189); d["hydro_cm"]=costs("CM Rec Par.","CC",189); d["pre"]=costs("Preproc. Par.","AC",187)
    d["labor"]={"pyro":G("CM Rec Par.","BD484"),"hydro":G("CM Rec Par.","CD484")}
    d["maint"]={"pyro":G("CM Rec Par.","BD488"),"hydro":G("CM Rec Par.","CD488")}
    d["thru"]={"pyro":G("CM Rec Par.","BC25"),"hydro_cm":G("CM Rec Par.","CC25"),"pre":G("Preproc. Par.","AC14")}
    d["feed_pack"]=pairs("CM Rec Par.","BB","BC",28,50)
    d["feed_bm"]=pairs("CM Rec Par.","CB","CC",28,50)
    d["prod_pyro"]=pairs("CM Rec Par.","BB","BC",126,136)
    d["prod_hydro"]=pairs("CM Rec Par.","CB","CC",126,136)
    d["prod_pre"]=pairs("Preproc. Par.","AB","AC",102,105)
    d["fee"]={"stream1":G("Preproc. Par.","C95"),"stream2":G("Preproc. Par.","D95"),"applied":G("Preproc. Par.","C94")}
    d["out"]={f"{r}|{G('Output',f'I{r}')}":{"pyro":G("Output",f"J{r}"),"hydro":G("Output",f"K{r}")} for r in range(37,60)}
    d["prices"]={k:G("Materials",k.replace("D","B")) for k in PR}
    return d
R={}
for loc in ["U.S.","China","Korea"]:
    for chem in ["NMC(811)","NMC(622)","NMC(111)","LFP"]:
        R[f"single|{chem}|{loc}"]=run([(chem,4000)],loc); print("single",chem,loc,round(R[f"single|{chem}|{loc}"]["pyro_cm"]["ACC"]),flush=True)
    for nmc in ["NMC(811)","NMC(622)","NMC(111)"]:
        R[f"mix|{nmc}+LFP|{loc}"]=run([(nmc,2000),("LFP",2000)],loc); print("mix",nmc,loc,round(R[f"mix|{nmc}+LFP|{loc}"]["pyro_cm"]["ACC"]),flush=True)
json.dump(R,open("/tmp/eb/eb2023_runs_v3.json","w"),indent=1,default=str)
