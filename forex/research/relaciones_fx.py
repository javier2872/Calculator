import sys, runpy, io, contextlib, math, sqlite3
import numpy as np
from pathlib import Path

LAB = str(Path(__file__).with_name("lab_fx.py"))   # reutiliza los datos y funciones del laboratorio
sys.argv = [LAB, sys.argv[1]]
with contextlib.redirect_stdout(io.StringIO()):
    G = runpy.run_path(LAB)
dates, T, pairs, C, R, mseries, month_end = [G[x] for x in "dates T pairs C R mseries month_end".split()]
c = sqlite3.connect(sys.argv[1])
# Ibex a partes iguales (riesgo) desde prices_best
rows = c.execute("SELECT instrument_id, date, adj_close FROM prices_best WHERE adj_close>0").fetchall()
px = {}
for i, d, v in rows: px.setdefault(i, {})[d] = v
ib = np.zeros(T); last = {}
for t, d in enumerate(dates):
    rs = []
    for i, s in px.items():
        if d in s and i in last: rs.append(s[d]/last[i]-1)
        if d in s: last[i] = s[d]
    ib[t] = np.mean(rs) if rs else 0
IBEX = np.cumprod(1+ib)
F = {"Ibex (apetito por riesgo)": IBEX, "Petróleo Brent": mseries("BRENT"), "Oro (desde 2020)": mseries("GOLD"),
     "Gas EE. UU.": mseries("GAS_HENRY_HUB"), "Diferencial BCE−Fed": None}
ecb, fed = mseries("ECB_DFR"), mseries("FED_FUNDS")
wk = [t for t in range(5, T, 5)]
def wret(x): return np.array([x[b]/x[a]-1 if np.isfinite(x[a]) and np.isfinite(x[b]) and x[a] else np.nan for a, b in zip(wk[:-1], wk[1:])])
print("Correlación semanal 2017-2026 (+ = el par sube cuando sube el factor; |r|<0,15 débil):")
print(f"{'':28}" + "".join(f"{p:>8}" for p in pairs))
for n, x in F.items():
    if x is None:
        dw = np.array([(ecb[b]-fed[b])-(ecb[a]-fed[a]) for a, b in zip(wk[:-1], wk[1:])])
    else: dw = wret(x)
    line = []
    for k in range(len(pairs)):
        pw = wret(C[k]); m = np.isfinite(pw) & np.isfinite(dw) & (dw != 0)
        line.append(np.corrcoef(pw[m], dw[m])[0, 1] if m.sum() > 30 else np.nan)
    print(f"{n:28}" + "".join(f"{v:8.2f}" for v in line))
print("\n¿Anticipa el movimiento del último mes del factor la rentabilidad del par el MES SIGUIENTE? (t > 2 sería significativo)")
ME = [t for t in range(T-1) if month_end[t] and dates[t] >= "2017-12"]
cnt = sig = 0
for n, x in F.items():
    ts = []
    for k in range(len(pairs)):
        up, dn = [], []
        for a, b in zip(ME[:-1], ME[1:]):
            if x is None: f = (ecb[a]-fed[a]) - (ecb[a-21]-fed[a-21])
            else: f = x[a]/x[a-21]-1 if np.isfinite(x[a-21]) else np.nan
            if not np.isfinite(f) or f == 0: continue
            (up if f > 0 else dn).append(C[k, b]/C[k, a]-1)
        if len(up) > 5 and len(dn) > 5:
            t = (np.mean(up)-np.mean(dn))/math.sqrt(np.var(up, ddof=1)/len(up)+np.var(dn, ddof=1)/len(dn)); ts.append(t)
            cnt += 1; sig += abs(t) > 2
        else: ts.append(np.nan)
    print(f"{n:28}" + "".join(f"{v:8.1f}" for v in ts))
print(f"\nPruebas: {cnt}; con |t|>2: {sig} (por azar se esperarían ~{cnt*0.05:.0f})")
