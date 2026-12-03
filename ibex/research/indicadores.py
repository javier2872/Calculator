"""Ichimoku, Bollinger y Supertrend con parámetros estándar, frente a referencias. Solo lectura."""
import sqlite3, sys, math, statistics
from collections import defaultdict
c = sqlite3.connect(sys.argv[1]); c.row_factory = sqlite3.Row
COST = 0.001
insts = [r["id"] for r in c.execute("SELECT id FROM instruments ORDER BY ticker")]
raw = defaultdict(dict)
for r in c.execute("SELECT instrument_id, date, high, low, close, adj_close FROM prices_best WHERE adj_close>0 AND close>0 ORDER BY date"):
    f = r["adj_close"]/r["close"]
    raw[r["instrument_id"]][r["date"]] = (r["adj_close"], (r["high"] or r["close"])*f, (r["low"] or r["close"])*f)
dates = sorted({d for v in raw.values() for d in v}); T, K = len(dates), len(insts)
px=[[None]*T for _ in insts]; hi=[[None]*T for _ in insts]; lo=[[None]*T for _ in insts]
first=[T]*K
for k,iid in enumerate(insts):
    last=None
    for t,d in enumerate(dates):
        if d in raw[iid]:
            last=raw[iid][d]
            if first[k]==T: first[k]=t
        if last: px[k][t],hi[k][t],lo[k][t]=last
ret=[[(px[k][t]/px[k][t-1]-1) if t>first[k] else 0.0 for t in range(T)] for k in range(K)]
alive=lambda k,t: t>=first[k]
def sma(k,t,n):
    if t-first[k]+1<n: return None
    return sum(px[k][t-n+1:t+1])/n
def std(k,t,n):
    if t-first[k]+1<n: return None
    return statistics.pstdev(px[k][t-n+1:t+1])
def mid(k,t,n):  # (máx máximos + mín mínimos)/2
    if t-first[k]+1<n: return None
    return (max(hi[k][t-n+1:t+1])+min(lo[k][t-n+1:t+1]))/2
month_end={t for t in range(T-1) if dates[t][:7]!=dates[t+1][:7]}

def run(fn, daily=True):
    w={}; pending=None; rets=[]; expo=[]
    for t in range(T):
        r=sum(wk*ret[k][t] for k,wk in w.items())
        if pending is not None:
            r-=sum(abs(pending.get(k,0)-w.get(k,0)) for k in set(pending)|set(w))*COST; w=pending; pending=None
        rets.append(r); expo.append(sum(w.values()))
        if daily or t in month_end:
            nw=fn(t)
            if nw is not None: pending=nw
    return rets, expo

def sleeve(rule):
    """Una porción 1/N por valor; rule(k,t,held)->bool (mantener/entrar)."""
    held=[False]*K
    def f(t):
        al=[k for k in range(K) if alive(k,t)]
        for k in al: held[k]=rule(k,t,held[k])
        return {k:1/len(al) for k in al if held[k]}
    return f

def ichimoku(k,t,h):
    if t-first[k]<52+26: return False
    ten,kij=mid(k,t,9),mid(k,t,26)
    a=(mid(k,t-26,9)+mid(k,t-26,26))/2; b=mid(k,t-26,52)
    top,bot=max(a,b),min(a,b); p=px[k][t]
    if not h: return p>top and ten>kij
    return not (p<bot or ten<kij)
def boll_rev(k,t,h):
    m,s=sma(k,t,20),std(k,t,20)
    if m is None: return False
    p=px[k][t]
    return (p<m-2*s) if not h else not (p>m)
def boll_brk(k,t,h):
    m,s=sma(k,t,20),std(k,t,20)
    if m is None: return False
    p=px[k][t]
    return (p>m+2*s) if not h else not (p<m)
def boll_rev_trend(k,t,h):
    s200=sma(k,t,200)
    if not h and (s200 is None or px[k][t]<=s200): return False
    return boll_rev(k,t,h)
# Supertrend precalculado
ST=[[None]*T for _ in range(K)]
for k in range(K):
    atr=None; fu=fl=None; trend=1
    for t in range(first[k]+1,T):
        tr=max(hi[k][t]-lo[k][t],abs(hi[k][t]-px[k][t-1]),abs(lo[k][t]-px[k][t-1]))
        if t-first[k]<10:
            atr=(tr if atr is None else atr+tr);
            if t-first[k]==9: atr/=9
            continue
        atr=atr+(tr-atr)/10
        hl2=(hi[k][t]+lo[k][t])/2; bu,bl=hl2+3*atr,hl2-3*atr
        pfu,pfl=fu,fl
        fu=bu if pfu is None or bu<pfu or px[k][t-1]>pfu else pfu
        fl=bl if pfl is None or bl>pfl or px[k][t-1]<pfl else pfl
        if pfu is not None:
            if trend==-1 and px[k][t]>pfu: trend=1
            elif trend==1 and px[k][t]<pfl: trend=-1
        ST[k][t]=trend
supertrend=lambda k,t,h: ST[k][t]==1
def faber(k,t,h):
    s=sma(k,t,200); return bool(s and px[k][t]>s)
def bh(t):
    al=[k for k in range(K) if alive(k,t)]; return {k:1/len(al) for k in al}
def mom(t):
    cand=sorted(((px[k][t-21]/px[k][t-252]-1,k) for k in range(K) if t-first[k]>=252), reverse=True)
    return {k:0.1 for _,k in cand[:10]} if len(cand)>=10 else {}

S={"Comprar y mantener":run(bh),
   "Momentum 12-1 (10 mejores, mensual)":run(mom,daily=False),
   "Media 200 (Faber, mensual)":run(sleeve(faber),daily=False),
   "Ichimoku: precio sobre la nube y Tenkan>Kijun":run(sleeve(ichimoku)),
   "Supertrend (10, 3)":run(sleeve(supertrend)),
   "Bollinger rebote: < banda inf., salida en la media":run(sleeve(boll_rev)),
   "Bollinger rebote solo sobre media 200":run(sleeve(boll_rev_trend)),
   "Bollinger ruptura: > banda sup., salida en la media":run(sleeve(boll_brk))}
start=next(t for t,d in enumerate(dates) if d>="2018-01-01"); mid22=next(t for t,d in enumerate(dates) if d>="2022-01-01")
def met(rs):
    v=pk=1; mdd=0
    for r in rs: v*=1+r; pk=max(pk,v); mdd=min(mdd,v/pk-1)
    vol=statistics.pstdev(rs)*math.sqrt(252)
    return v**(252/len(rs))-1, vol, (statistics.fmean(rs)*252/vol if vol else 0), mdd
def win(rs,a,b):
    v=1
    for d,r in zip(dates,rs):
        if a<=d<=b: v*=1+r
    return v-1
print(f"{'':52}{'Anual':>7}{'Sharpe':>7}{'CaídaMáx':>9}{'Covid':>8}{'Sh18-21':>8}{'Sh22-26':>8}{'Invertido':>10}")
for n,(rs,ex) in S.items():
    cg,vol,sh,mdd=met(rs[start:])
    print(f"{n:52}{cg:7.1%}{sh:7.2f}{mdd:9.1%}{win(rs,'2020-02-19','2020-03-16'):8.1%}{met(rs[start:mid22])[2]:8.2f}{met(rs[mid22:])[2]:8.2f}{statistics.fmean(ex[start:]):10.0%}")
