#!/usr/bin/env python3
"""DLT V3.2: parallel V3.0/V3.1 frozen predictions, settlements and rolling backtests."""
import argparse, csv, hashlib, json, math
from pathlib import Path
from datetime import datetime

ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/"data/processed/dlt_draws.csv"
PRED=ROOT/"data/predictions/dlt_v32_predictions.jsonl"
SETTLE=ROOT/"data/predictions/dlt_v32_settlements.jsonl"
WINDOW=100

def now(): return datetime.now().astimezone().isoformat(timespec="seconds")
def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def read_draws(path):
    rows=[]
    with open(path,encoding="utf-8-sig",newline="") as f:
        for r in csv.DictReader(f):
            if r.get("lottery_type","dlt").lower()!="dlt": continue
            d={"period":int(r["period_id"]),"front":[int(r[f"front_{i}"]) for i in range(1,6)],"back":[int(r[f"back_{i}"]) for i in range(1,3)]}
            if len(set(d["front"]))!=5 or any(x<1 or x>35 for x in d["front"]): raise ValueError(f"Invalid front numbers: {d}")
            if len(set(d["back"]))!=2 or any(x<1 or x>12 for x in d["back"]): raise ValueError(f"Invalid back numbers: {d}")
            # Historical source CSV contains a few valid draws with unsorted columns; order is irrelevant to a lottery combination. Normalize in memory after range/uniqueness validation.\n            d["front"].sort(); d["back"].sort()
            rows.append(d)
    rows.sort(key=lambda x:x["period"])
    ids=[x["period"] for x in rows]
    if len(ids)!=len(set(ids)): raise ValueError("Duplicate draw periods")
    return rows
def pct(a):
    ix=sorted(range(len(a)),key=lambda i:(a[i],i)); out=[0.0]*len(a); i=0
    while i<len(ix):
        j=i+1
        while j<len(ix) and a[ix[j]]==a[ix[i]]: j+=1
        v=((i+j-1)/2)/(len(a)-1) if len(a)>1 else 0.0
        for k in range(i,j): out[ix[k]]=v
        i=j
    return out
def borda(a): return [sum(x<v for x in a)+sum(x==v for x in a)/2 for v in a]
def rank(a): return [i+1 for i in sorted(range(len(a)),key=lambda i:(-a[i],i+1))]
def pagerank(draws,zone,n):
    adj=[[0.0]*n for _ in range(n)]
    for age,d in enumerate(reversed(draws[-50:])):
        w=5 if age<5 else 3 if age<10 else 2 if age<20 else 1
        nums=d[zone]
        for i,x in enumerate(nums):
            for y in nums[i+1:]: adj[x-1][y-1]+=w; adj[y-1][x-1]+=w
    pr=[1/n]*n
    for _ in range(50):
        nxt=[.15/n]*n
        for i in range(n):
            total=sum(adj[i])
            if total:
                for j,e in enumerate(adj[i]):
                    if e: nxt[j]+=.85*pr[i]*e/total
            else:
                add=.85*pr[i]/n
                nxt=[v+add for v in nxt]
        pr=nxt
    return pr
def scores(draws,zone,n):
    p=1/7 if zone=="front" else 1/6
    counts=[0]*n; decay=[0.0]*n
    for age,d in enumerate(reversed(draws[-WINDOW:])):
        for x in d[zone]: counts[x-1]+=1; decay[x-1]+=2**(-age/20)
    z100=[(v-WINDOW*p)/math.sqrt(WINDOW*p*(1-p)) for v in counts]
    def zw(w):
        c=[0]*n
        for d in draws[-w:]:
            for x in d[zone]: c[x-1]+=1
        return [(v-w*p)/math.sqrt(w*p*(1-p)) for v in c]
    multi=[(a+b+c)/3 for a,b,c in zip(z100,zw(50),zw(20))]
    pr=pagerank(draws,zone,n)
    v30=[a+b+c for a,b,c in zip(borda(multi),borda(decay),borda(pr))]
    if zone=="front": v31=[.7*a+.3*b for a,b in zip(pct(z100),pct(pr))]
    else: v31=[.7*a+.2*b+.1*c for a,b,c in zip(pct(z100),pct(decay),pct(pr))]
    return {"V3.0":v30,"V3.1":v31}
def load_jsonl(path):
    p=Path(path)
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()] if p.exists() else []
def append_jsonl(path,obj):
    p=Path(path); p.parent.mkdir(parents=True,exist_ok=True)
    with p.open("a",encoding="utf-8") as f: f.write(json.dumps(obj,ensure_ascii=False,sort_keys=True)+"\n")
def predict(a):
    data=Path(a.data); draws=read_draws(data)
    if len(draws)<WINDOW: raise SystemExit("Need at least 100 historical draws")
    target=int(a.target_period)
    if target<=draws[-1]["period"]: raise SystemExit("Target period must be later than latest draw")
    if any(x["target_period"]==target for x in load_jsonl(a.predictions)): raise SystemExit("Prediction already frozen for this target period")
    h=draws[-WINDOW:]; fs=scores(h,"front",35); bs=scores(h,"back",12)
    rec={"schema":"dlt-v32-prediction-v1","created_at":now(),"target_period":target,"cutoff_period":h[-1]["period"],"window":WINDOW,"data_sha256":sha(data),"models":{},"status":"FROZEN_UNSETTLED",
         "algorithm":{"V3.0":"Borda(Z100/50/20)+Borda(decay half-life 20)+Borda(weighted co-occurrence PageRank)","V3.1":"front: 70% percentile(Z100)+30% percentile(PageRank); back: 70% percentile(Z100)+20% percentile(decay)+10% percentile(PageRank)","tie_break":"equal score -> smaller number first"}}
    for m in ("V3.0","V3.1"):
        fr,br=rank(fs[m]),rank(bs[m])
        rec["models"][m]={"front_rank":fr,"back_rank":br,"front_top5":fr[:5],"front_top10":fr[:10],"back_top2":br[:2],"back_top4":br[:4],"front_pool22":fr[:22],"back_pool9":br[:9]}
    append_jsonl(a.predictions,rec); print(json.dumps(rec,ensure_ascii=False,indent=2))
def settle(a):
    draws={x["period"]:x for x in read_draws(a.data)}; preds=load_jsonl(a.predictions); old=load_jsonl(a.settlements); done={x["target_period"] for x in old}; added=0
    for p in preds:
        t=p["target_period"]
        if t in done or t not in draws: continue
        d=draws[t]; out={"schema":"dlt-v32-settlement-v1","settled_at":now(),"target_period":t,"cutoff_period":p["cutoff_period"],"actual_front":d["front"],"actual_back":d["back"],"models":{}}
        for m,x in p["models"].items():
            out["models"][m]={"front_top5_hits":len(set(d["front"])&set(x["front_top5"])),"front_top10_hits":len(set(d["front"])&set(x["front_top10"])),"back_top2_hits":len(set(d["back"])&set(x["back"])),"back_top4_hits":len(set(d["back"])&set(x["back_top4"])),"front_pool22_hits":len(set(d["front"])&set(x["front_pool22"])),"back_pool9_hits":len(set(d["back"])&set(x["back_pool9"])),"all_7_in_pools":set(d["front"]).issubset(x["front_pool22"]) and set(d["back"]).issubset(x["back_pool9"])}
        out["prediction_sha256"]=hashlib.sha256(json.dumps(p,ensure_ascii=False,sort_keys=True).encode()).hexdigest()
        append_jsonl(a.settlements,out); print(json.dumps(out,ensure_ascii=False)); added+=1
    print(f"New settlements: {added}")
def backtest(a):
    draws=read_draws(a.data); totals={m:{k:0 for k in ("front_top5_hits","front_top10_hits","back_top2_hits","back_top4_hits")} for m in ("V3.0","V3.1")}; count=0
    for i in range(WINDOW,len(draws)):
        d=draws[i]
        if d["period"]<int(a.start_period): continue
        h=draws[i-WINDOW:i]; fs=scores(h,"front",35); bs=scores(h,"back",12); count+=1
        for m in totals:
            fr,br=rank(fs[m]),rank(bs[m])
            vals={"front_top5_hits":len(set(d["front"])&set(fr[:5])),"front_top10_hits":len(set(d["front"])&set(fr[:10])),"back_top2_hits":len(set(d["back"])&set(br[:2])),"back_top4_hits":len(set(d["back"])&set(br[:4]))}
            for k,v in vals.items(): totals[m][k]+=v
    print(json.dumps({"targets":count,"start_period":a.start_period,"totals":totals,"note":"Historical coverage is not a guarantee of future lottery results."},ensure_ascii=False,indent=2))
def main():
    p=argparse.ArgumentParser(description=__doc__); s=p.add_subparsers(dest="cmd",required=True)
    def common(x):
        x.add_argument("--data",default=str(DATA)); x.add_argument("--predictions",default=str(PRED)); x.add_argument("--settlements",default=str(SETTLE))
    x=s.add_parser("predict"); common(x); x.add_argument("--target-period",required=True); x.set_defaults(fn=predict)
    x=s.add_parser("settle"); common(x); x.set_defaults(fn=settle)
    x=s.add_parser("backtest"); common(x); x.add_argument("--start-period",default="2023000"); x.set_defaults(fn=backtest)
    a=p.parse_args(); a.fn(a)
if __name__=="__main__": main()
