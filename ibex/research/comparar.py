"""Compara estrategias conocidas con parámetros estándar (sin ajustar) sobre prices_best. Solo lectura."""
import sqlite3, sys, math, statistics
from collections import defaultdict
c = sqlite3.connect(sys.argv[1]); c.row_factory = sqlite3.Row
COST = 0.001
insts = [r["id"] for r in c.execute("SELECT id FROM instruments ORDER BY ticker")]
raw = defaultdict(dict)
for r in c.execute("SELECT instrument_id, date, adj_close FROM prices_best WHERE adj_close>0 ORDER BY date"):
    raw[r["instrument_id"]][r["date"]] = r["adj_close"]
dates = sorted({d for v in raw.values() for d in v})
T, K = len(dates), len(insts)
px = [[None]*T for _ in insts]   # precio con arrastre
has = [[False]*T for _ in insts]
for k, iid in enumerate(insts):
    last = None
    for t, d in enumerate(dates):
        if d in raw[iid]: last = raw[iid][d]; has[k][t] = True
        px[k][t] = last
first = [next((t for t in range(T) if has[k][t]), T) for k in range(K)]
ret = [[(px[k][t]/px[k][t-1]-1) if t and px[k][t-1] and px[k][t] and t > first[k] else 0.0 for t in range(T)] for k in range(K)]
def alive(k, t): return t >= first[k]
def sma(k, t, n):
    if t - first[k] + 1 < n: return None
    return sum(px[k][t-n+1:t+1]) / n
def rsi2(k):
    out = [None]*T; g = l = None; a = 1/2
    for t in range(first[k]+1, T):
        ch = px[k][t]-px[k][t-1]; up, dn = max(ch,0), max(-ch,0)
        if g is None:
            if t - first[k] >= 2:
                g = (max(px[k][t-1]-px[k][t-2],0)+up)/2; l = (max(px[k][t-2]-px[k][t-1],0)+dn)/2
        else:
            g = g + a*(up-g); l = l + a*(dn-l)
        if g is not None: out[t] = 100 if l == 0 else 100 - 100/(1+g/l)
    return out
month_end = [t for t in range(T-1) if dates[t][:7] != dates[t+1][:7]]
me_set = set(month_end)

def run(weight_fn, daily=False):
    """weight_fn(t) -> {k: peso} decidido al cierre de t; se aplica desde el cierre de t+1 (rentabilidad de t+2)."""
    w = {}; pending = None; rets = []
    for t in range(T):
        r = sum(wk*ret[k][t] for k, wk in w.items())
        # la orden decidida ayer se ejecuta hoy al cierre
        if pending is not None:
            # deriva de pesos por el rendimiento de hoy antes de rebalancear
            turnover = sum(abs(pending.get(k,0)-w.get(k,0)) for k in set(pending)|set(w))
            r -= turnover*COST; w = pending; pending = None
        rets.append(r)
        if daily or t in me_set:
            nw = weight_fn(t)
            if nw is not None: pending = nw
    return rets

def bh(t):
    al = [k for k in range(K) if alive(k,t)]; return {k:1/len(al) for k in al}
def sma200(t):
    al = [k for k in range(K) if alive(k,t)]; return {k:1/len(al) for k in al if (s:=sma(k,t,200)) and px[k][t] > s}
def mom(n_top, filt=False):
    def f(t):
        cand = []
        for k in range(K):
            if t - first[k] < 252: continue
            m = px[k][t-21]/px[k][t-252]-1; cand.append((m,k))
        if len(cand) < n_top: return {}
        cand.sort(reverse=True); top = [k for _,k in cand[:n_top]]
        if filt: return {k:1/n_top for k in top if (s:=sma(k,t,200)) and px[k][t] > s}
        return {k:1/n_top for k in top}
    return f
def lowvol(n_top):
    def f(t):
        cand = []
        for k in range(K):
            if t - first[k] < 252: continue
            rs = ret[k][t-251:t+1]; cand.append((statistics.pstdev(rs),k))
        if len(cand) < n_top: return {}
        cand.sort(); return {k:1/n_top for _,k in cand[:n_top]}
    return f
R2 = [rsi2(k) for k in range(K)]
held = [False]*K
def connors(t):
    al = [k for k in range(K) if alive(k,t)]; n = len(al)
    for k in al:
        s200, s5 = sma(k,t,200), sma(k,t,5)
        if not held[k]:
            if s200 and px[k][t] > s200 and R2[k][t] is not None and R2[k][t] < 10: held[k] = True
        elif s5 and px[k][t] > s5: held[k] = False
    return {k:1/n for k in al if held[k]}

S = {"Comprar y mantener (35 a partes iguales)": run(bh, daily=True),
     "Media de 200 sesiones por valor (Faber, revisión mensual)": run(sma200),
     "Momentum 12-1: los 10 mejores, mensual": run(mom(10)),
     "Momentum 12-1 + filtro media 200": run(mom(10, True)),
     "Baja volatilidad: los 10 menos volátiles, mensual": run(lowvol(10)),
     "Connors RSI(2) <10 sobre media 200, salida > media 5": run(connors, daily=True)}
# exposición media
def expo_of(fn_rets): return None

start = next(t for t,d in enumerate(dates) if d >= "2018-01-01")
def met(rs):
    v=1; pk=1; mdd=0
    for r in rs: v*=1+r; pk=max(pk,v); mdd=min(mdd,v/pk-1)
    yrs=len(rs)/252; cagr=v**(1/yrs)-1; vol=statistics.pstdev(rs)*math.sqrt(252)
    sh=statistics.fmean(rs)*252/vol if vol else 0
    return cagr, vol, sh, mdd
def win(rs, a, b):
    v=1
    for d,r in zip(dates, rs):
        if a<=d<=b: v*=1+r
    return v-1
print(f"Periodo evaluado: {dates[start]} -> {dates[-1]} (desde 2018: hace falta 1 año de historia). Costes 0,1 % por lado; órdenes al cierre del día siguiente.\n")
print(f"{'':58}{'Anual':>7}{'Volat':>7}{'Sharpe':>7}{'CaídaMáx':>9}{'Covid':>8}{'18-21':>8}{'22-26':>8}")
for name, rs in S.items():
    rs2 = rs[start:]; cagr, vol, sh, mdd = met(rs2)
    a = met(rs[start:next(t for t,d in enumerate(dates) if d>="2022-01-01")])[2]
    b = met(rs[next(t for t,d in enumerate(dates) if d>="2022-01-01"):])[2]
    print(f"{name:58}{cagr:7.1%}{vol:7.1%}{sh:7.2f}{mdd:9.1%}{win(rs,'2020-02-19','2020-03-16'):8.1%}{a:8.2f}{b:8.2f}")
print("\n(18-21 y 22-26 = Sharpe en cada mitad del periodo)")
