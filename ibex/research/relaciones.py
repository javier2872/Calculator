"""Relación entre materias primas, divisas, MACD/RSI y las 35 acciones del Ibex.
Parte 1: correlaciones. Parte 2: modelo mensual entrenado solo con el pasado (walk-forward). Solo lectura."""
import sqlite3, sys, math, statistics
import numpy as np
sys.path.insert(0, sys.argv[2])
from trading_core import indicators
c = sqlite3.connect(sys.argv[1]); c.row_factory = sqlite3.Row
COST = 0.001
inst = c.execute("SELECT id, ticker FROM instruments ORDER BY ticker").fetchall()
tick = [r["ticker"] for r in inst]; K = len(inst)
raw = {r["id"]: {} for r in inst}
for r in c.execute("SELECT instrument_id, date, adj_close FROM prices_best WHERE adj_close>0"):
    raw[r["instrument_id"]][r["date"]] = r["adj_close"]
dates = sorted({d for v in raw.values() for d in v}); T = len(dates); di = {d: i for i, d in enumerate(dates)}
P = np.full((K, T), np.nan)
for k, r in enumerate(inst):
    for d, v in raw[r["id"]].items(): P[k, di[d]] = v
first = np.array([np.argmax(~np.isnan(P[k])) for k in range(K)])
for k in range(K):  # arrastre
    for t in range(first[k] + 1, T):
        if np.isnan(P[k, t]): P[k, t] = P[k, t - 1]
R = np.zeros((K, T)); R[:, 1:] = P[:, 1:] / P[:, :-1] - 1; R[np.isnan(R)] = 0
for k in range(K): R[k, :first[k] + 1] = 0

def series_daily(rows, lag_days=1):
    """Valor conocido en cada fecha de bolsa: última observación con fecha anterior (retraso de 1 día)."""
    out = np.full(T, np.nan); j = 0; last = np.nan
    obs = sorted(rows)
    for t, d in enumerate(dates):
        while j < len(obs) and obs[j][0] < d: last = obs[j][1]; j += 1
        out[t] = last
    return out
F = {}
for p in ("EURUSD", "EURGBP", "EURJPY", "EURCNH"):
    F[p] = series_daily([(r["date"], r["close"]) for r in c.execute(
        "SELECT d.date, d.close FROM fx_daily d JOIN fx_pairs p ON p.id=d.pair_id WHERE p.pair=? AND d.close>0", (p,))])
def macro(code):
    return [(r["date"], r["value"]) for r in c.execute(
        "SELECT o.date, o.value FROM macro_observations o JOIN macro_series s ON s.id=o.series_id WHERE s.code=? AND o.value>0", (code,))]
F["BRENT"] = series_daily(macro("BRENT")); F["GAS_EEUU"] = series_daily(macro("GAS_HENRY_HUB")); F["ORO"] = series_daily(macro("GOLD"))
# gas europeo mensual: el dato del mes M se publica a principios de M+1 -> se usa con 1 mes de retraso
ge = [(d[:8] + "01", v) for d, v in macro("GAS_EUROPA")]
from datetime import date
def plus_month(d):
    y, m = int(d[:4]), int(d[5:7]) + 1
    if m == 13: y, m = y + 1, 1
    return f"{y}-{m:02d}-28"
F["GAS_EUROPA"] = series_daily([(plus_month(plus_month(d)), v) for d, v in ge])  # mes M disponible desde fin de M+1
FR = {}
for f, s in F.items():
    r = np.zeros(T); r[1:] = s[1:] / s[:-1] - 1; r[~np.isfinite(r)] = 0; FR[f] = r
DAILY_F = ["BRENT", "GAS_EEUU", "ORO", "EURUSD", "EURGBP", "EURJPY", "EURCNH"]
NAMES = {"BRENT": "Petróleo Brent", "GAS_EEUU": "Gas EE. UU.", "GAS_EUROPA": "Gas Europa", "ORO": "Oro",
         "EURUSD": "EUR/USD", "EURGBP": "EUR/GBP", "EURJPY": "EUR/JPY", "EURCNH": "EUR/CNH"}

# ---------------- Parte 1: relaciones (rentabilidades semanales) ----------------
wk = [t for t in range(1, T) if dates[t] >= "2017-01-01" and (t == T - 1 or
      date.fromisoformat(dates[t]).isocalendar()[1] != date.fromisoformat(dates[t + 1]).isocalendar()[1])]
def wret(arr, ts):
    return np.array([arr[b] / arr[a] - 1 if arr[a] and arr[b] else np.nan for a, b in zip(ts[:-1], ts[1:])])
print("PARTE 1 · ¿Qué acciones se mueven con cada materia prima o divisa? (correlación semanal 2017-2026; oro desde 2020)")
print("   +1 = se mueven juntos · -1 = en sentido contrario · |r|<0,15 = relación débil\n")
corr = {}
for f in ["BRENT", "GAS_EEUU", "ORO", "EURUSD", "EURGBP", "EURJPY", "EURCNH"]:
    fw = wret(F[f], wk)
    for k in range(K):
        sw = wret(P[k], wk); m = np.isfinite(fw) & np.isfinite(sw) & (np.array(wk[:-1]) >= first[k])
        corr[(f, k)] = np.corrcoef(fw[m], sw[m])[0, 1] if m.sum() > 50 else np.nan
# gas europeo: mensual
me_all = [t for t in range(T - 1) if dates[t][:7] != dates[t + 1][:7]]
ge_raw = {d[:7]: v for d, v in ge}
for k in range(K):
    xs, ys = [], []
    for a, b in zip(me_all[:-1], me_all[1:]):
        ma, mb = dates[a][:7], dates[b][:7]
        if a >= first[k] and ma in ge_raw and mb in ge_raw and dates[b] >= "2017-01-01":
            xs.append(ge_raw[mb] / ge_raw[ma] - 1); ys.append(P[k, b] / P[k, a] - 1)
    corr[("GAS_EUROPA", k)] = np.corrcoef(xs, ys)[0, 1] if len(xs) > 24 else np.nan
for f in ["BRENT", "GAS_EUROPA", "GAS_EEUU", "ORO", "EURUSD", "EURGBP", "EURJPY", "EURCNH"]:
    vals = sorted(((corr[(f, k)], tick[k]) for k in range(K) if np.isfinite(corr[(f, k)])), reverse=True)
    avg = np.mean([v for v, _ in vals])
    top = ", ".join(f"{t} {v:+.2f}" for v, t in vals[:4]); bot = ", ".join(f"{t} {v:+.2f}" for v, t in vals[-3:][::-1])
    print(f"   {NAMES[f]:15} media {avg:+.2f} | más a favor: {top} | más en contra: {bot}")

# ---------------- Parte 2: modelo walk-forward ----------------
macd_h = np.full((K, T), np.nan); rsi = np.full((K, T), np.nan)
for k in range(K):
    cl = list(P[k, first[k]:])
    _, _, h = indicators.macd(cl, 12, 26, 9); rs = indicators.rsi(cl, 14)
    macd_h[k, first[k]:] = [np.nan if x is None else x for x in h]
    rsi[k, first[k]:] = [np.nan if x is None else x for x in rs]
ME = [t for t in range(T - 2) if dates[t][:7] != dates[t + 1][:7] and dates[t] >= "2017-12-01"]
def zs(x):
    m = np.isfinite(x); out = np.zeros_like(x)
    if m.sum() > 2 and np.std(x[m]) > 0: out[m] = (x[m] - x[m].mean()) / x[m].std()
    return np.clip(out, -3, 3)
TECH = ["MACD (histograma/precio)", "MACD: cambio 5 días", "MACD: acaba de cruzar al alza", "RSI 14", "RSI 14 sobreventa (<30)",
        "Rentab. último mes"]
MOM = ["Momentum 12-1"]
MAC = [f"Sensibilidad a {NAMES[f]} x su movimiento del mes" for f in DAILY_F]
rows = {}  # (mes_idx) -> (X dict, ids, y)
for mi, t in enumerate(ME):
    ks = [k for k in range(K) if t - first[k] >= 252]
    if len(ks) < 15: continue
    X = {}
    X[TECH[0]] = zs(np.array([macd_h[k, t] / P[k, t] for k in ks]))
    X[TECH[1]] = zs(np.array([(macd_h[k, t] - macd_h[k, t - 5]) / P[k, t] for k in ks]))
    X[TECH[2]] = zs(np.array([float(np.nanmin(macd_h[k, t - 5:t]) <= 0 < macd_h[k, t]) for k in ks]))
    X[TECH[3]] = zs(np.array([rsi[k, t] for k in ks]))
    X[TECH[4]] = zs(np.array([float(rsi[k, t] < 30) for k in ks]))
    X[TECH[5]] = zs(np.array([P[k, t] / P[k, t - 21] - 1 for k in ks]))
    X[MOM[0]] = zs(np.array([P[k, t - 21] / P[k, t - 252] - 1 for k in ks]))
    for f, name in zip(DAILY_F, MAC):
        fr = FR[f][t - 251:t + 1]; mv = F[f][t] / F[f][t - 21] - 1 if np.isfinite(F[f][t - 21]) else np.nan
        if not np.isfinite(mv) or np.isnan(F[f][t - 251]):
            X[name] = np.zeros(len(ks)); continue
        b = np.array([np.cov(R[k, t - 251:t + 1], fr)[0, 1] / (np.var(fr) or 1) for k in ks])
        X[name] = zs(b * mv)
    nxt = ME[mi + 1] if mi + 1 < len(ME) else None
    y = None
    if nxt is not None:
        fwd = np.array([P[k, nxt + 1] / P[k, t + 1] - 1 for k in ks]); y = fwd - fwd.mean()
    rows[mi] = (X, ks, y)

def ridge(Xm, y, lam=10.0):
    return np.linalg.solve(Xm.T @ Xm + lam * np.eye(Xm.shape[1]), Xm.T @ y)
MIN_TRAIN = 24
OOS_START = "2020-01-01"
def walk(feats, label):
    preds = {}; ics = []; coefs = []
    for mi in sorted(rows):
        if dates[ME[mi]] < OOS_START: continue
        tr = [j for j in rows if j < mi and rows[j][2] is not None and j + 1 <= mi]
        if len(tr) < MIN_TRAIN: continue
        Xtr = np.vstack([np.column_stack([rows[j][0][f] for f in feats]) for j in tr])
        ytr = np.concatenate([rows[j][2] for j in tr])
        w = ridge(Xtr, ytr); coefs.append(w)
        X, ks, y = rows[mi]; p = np.column_stack([X[f] for f in feats]) @ w
        preds[mi] = dict(zip(ks, p))
        if y is not None:
            rp = np.argsort(np.argsort(p)); ry = np.argsort(np.argsort(y)); ics.append(np.corrcoef(rp, ry)[0, 1])
    return preds, ics, np.mean(coefs, axis=0)
def backtest(pick):
    """pick(mi) -> lista de valores; pesos iguales; se opera al cierre del día siguiente al fin de mes."""
    w = {}; rets = []; sched = {ME[mi] + 1: mi for mi in rows}
    for t in range(T):
        r = sum(wk * R[k, t] for k, wk in w.items())
        if t in sched and dates[ME[sched[t]]] >= OOS_START:
            sel = pick(sched[t])
            if sel is not None:
                nw = {k: 1 / len(sel) for k in sel} if sel else {}
                r -= sum(abs(nw.get(k, 0) - w.get(k, 0)) for k in set(nw) | set(w)) * COST; w = nw
        rets.append(r)
    return np.array(rets)
start = next(t for t in range(T) if dates[t] >= OOS_START)
def met(rs):
    rs = rs[start:]; v = np.cumprod(1 + rs); mdd = (v / np.maximum.accumulate(v) - 1).min()
    vol = rs.std() * math.sqrt(252); return v[-1] ** (252 / len(rs)) - 1, (rs.mean() * 252 / vol if vol else 0), mdd
def win(rs, a, b):
    return np.prod([1 + r for d, r in zip(dates, rs) if a <= d <= b]) - 1
print("\nPARTE 2 · Modelo mensual: cada fin de mes puntúa las acciones y compra las 10 mejores (vende las que salen).")
print("   Aprende SOLO de los meses anteriores y se evalúa en 2020-2026 (meses que no ha visto). Costes 0,1 % por lado.")
print("   'Acierto ordenando' = correlación entre la puntuación y lo que hizo cada acción el mes siguiente (0 = azar).\n")
variants = [("Solo MACD y RSI", TECH), ("MACD y RSI + momentum", TECH + MOM),
            ("MACD y RSI + materias primas y divisas", TECH + MAC), ("Todo: MACD, RSI, momentum, materias y divisas", TECH + MOM + MAC)]
print(f"   {'':48}{'Anual':>7}{'Sharpe':>7}{'CaídaMáx':>9}{'Covid':>8}{'Acierto ord.':>13}{'t':>6}")
bh = backtest(lambda mi: [k for k in range(K) if ME[mi] >= first[k]])
c1, s1, d1 = met(bh); print(f"   {'Comprar y mantener':48}{c1:7.1%}{s1:7.2f}{d1:9.1%}{win(bh,'2020-02-19','2020-03-16'):8.1%}")
mo = backtest(lambda mi: [k for _, k in sorted(zip(rows[mi][0][MOM[0]], rows[mi][1]), reverse=True)[:10]])
c1, s1, d1 = met(mo); print(f"   {'Momentum 12-1 (referencia)':48}{c1:7.1%}{s1:7.2f}{d1:9.1%}{win(mo,'2020-02-19','2020-03-16'):8.1%}")
store = {}
for label, feats in variants:
    preds, ics, coef = walk(feats, label); store[label] = (feats, coef)
    bt = backtest(lambda mi, preds=preds: [k for k, _ in sorted(preds[mi].items(), key=lambda x: -x[1])[:10]] if mi in preds else None)
    cg, sh, dd = met(bt); ic = np.mean(ics); tt = ic / (np.std(ics) / math.sqrt(len(ics)))
    print(f"   {label:48}{cg:7.1%}{sh:7.2f}{dd:9.1%}{win(bt,'2020-02-19','2020-03-16'):8.1%}{ic:13.3f}{tt:6.1f}")
print("\n   Peso medio que el modelo completo da a cada factor (+ = favorece comprar; - = favorece vender):")
feats, coef = store["Todo: MACD, RSI, momentum, materias y divisas"]
for f, w in sorted(zip(feats, coef), key=lambda x: -abs(x[1])):
    print(f"     {f:58}{w*100:+.2f}")
