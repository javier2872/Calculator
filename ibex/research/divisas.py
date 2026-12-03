"""¿Ayudan los cruces del euro a predecir el Ibex o a mejorar el momentum? Solo lectura."""
import sqlite3, sys, math, statistics, runpy
from collections import defaultdict
sys.argv=[sys.argv[0], sys.argv[1]]
import io, contextlib
buf=io.StringIO()
with contextlib.redirect_stdout(buf):
    G=runpy.run_path(sys.argv[0].replace("divisas.py","indicadores.py"))   # reutiliza datos y funciones
dates,T,K,px,first,run,met,win,bh,mom,alive=[G[x] for x in "dates T K px first run met win bh mom alive".split()]
c=sqlite3.connect(sys.argv[1]); c.row_factory=sqlite3.Row
fx={}
for p in ("EURUSD","EURGBP","EURJPY","EURCNH"):
    rows=c.execute("SELECT d.date,d.close FROM fx_daily d JOIN fx_pairs p ON p.id=d.pair_id WHERE p.pair=? AND d.close>0 ORDER BY d.date",(p,)).fetchall()
    m={r["date"]:r["close"] for r in rows}; s=[]; last=None
    for d in dates:
        last=m.get(d,last); s.append(last)
    fx[p]=s
bh_r,_=S_bh=run(bh); mom_r,_=run(mom,daily=False)
ME=[t for t in range(T-1) if dates[t][:7]!=dates[t+1][:7] and dates[t]>="2017-12-01"]
def fwd(rs,t,t2):
    v=1
    for x in rs[t+1:t2+1]: v*=1+x
    return v-1
def tstat(a,b):
    if len(a)<3 or len(b)<3: return float("nan")
    return (statistics.fmean(a)-statistics.fmean(b))/math.sqrt(statistics.variance(a)/len(a)+statistics.variance(b)/len(b))
print("1) Correlación diaria entre el Ibex (35 a partes iguales) y cada cruce, 2017-2026:")
for p,s in fx.items():
    fr=[(s[t]/s[t-1]-1) if s[t] and s[t-1] else 0 for t in range(1,T)]
    a=[bh_r[t] for t in range(1,T) if dates[t]>="2017-01-01"]; b=[fr[t-1] for t in range(1,T) if dates[t]>="2017-01-01"]
    print(f"   {p}: {statistics.correlation(a,b):+.2f}   (positivo = el Ibex sube cuando sube el euro)")
print("\n2) ¿Predice el movimiento pasado del euro la rentabilidad del MES SIGUIENTE?")
print("   Media mensual siguiente cuando el euro venía subiendo vs bajando; t>2 sería significativo (24 pruebas: ~1 saldría por azar)")
print(f"   {'':16}{'':8}{'Ibex sube€':>11}{'Ibex baja€':>11}{'t':>6}{'Mom sube€':>11}{'Mom baja€':>11}{'t':>6}")
for p,s in fx.items():
    for lb,name in ((21,"1 mes"),(63,"3 meses"),(252,"12 meses")):
        ub,db,um,dm=[],[],[],[]
        for i in range(len(ME)-1):
            t,t2=ME[i],ME[i+1]
            if t<lb or not s[t-lb]: continue
            up=s[t]/s[t-lb]-1>0
            (ub if up else db).append(fwd(bh_r,t,t2)); (um if up else dm).append(fwd(mom_r,t,t2))
        print(f"   {p:8}{name:16}{statistics.fmean(ub):11.2%}{statistics.fmean(db):11.2%}{tstat(ub,db):6.1f}{statistics.fmean(um):11.2%}{statistics.fmean(dm):11.2%}{tstat(um,dm):6.1f}")
print("\n3) Filtro de riesgo fijado de antemano: EUR/JPY como termómetro (si el yen se dispara, hay miedo).")
print("   Momentum solo si EUR/JPY está sobre su media de 200 sesiones; si no, liquidez. Y lo mismo con cada cruce, por transparencia.")
def sma(s,t,n):
    if t<n or any(x is None for x in s[t-n+1:t+1]): return None
    return sum(s[t-n+1:t+1])/n
start=next(t for t,d in enumerate(dates) if d>="2018-01-01"); mid=next(t for t,d in enumerate(dates) if d>="2022-01-01")
def show(n,rs):
    cg,vol,sh,mdd=met(rs[start:])
    print(f"   {n:44}{cg:7.1%}{sh:7.2f}{mdd:9.1%}{win(rs,'2020-02-19','2020-03-16'):8.1%}{met(rs[start:mid])[2]:8.2f}{met(rs[mid:])[2]:8.2f}")
print(f"   {'':44}{'Anual':>7}{'Sharpe':>7}{'CaídaMáx':>9}{'Covid':>8}{'Sh18-21':>8}{'Sh22-26':>8}")
show("Comprar y mantener",bh_r); show("Momentum sin filtro",mom_r)
for p in ("EURJPY","EURUSD","EURGBP","EURCNH"):
    s=fx[p]
    def f(t,s=s):
        m=sma(s,t,200)
        return mom(t) if (m is None or s[t]>m) else {}
    rs,_=run(f,daily=False); show(f"Momentum + filtro {p} > media 200",rs)
