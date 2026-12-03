"""Análisis de riesgo de la estrategia A (con y sin stop de pérdidas). Solo lee la base de datos."""
import sqlite3, sys, math, random, statistics
from collections import defaultdict

DB = sys.argv[1]
COST = 0.001
c = sqlite3.connect(DB); c.row_factory = sqlite3.Row

def load(iid):
    rows = c.execute("SELECT date, open, high, low, close, adj_close FROM prices_best WHERE instrument_id=? "
                     "AND close>0 AND adj_close>0 AND open>0 ORDER BY date", (iid,)).fetchall()
    d = [r["date"] for r in rows]; f = [r["adj_close"] / r["close"] for r in rows]
    o = [r["open"] * k for r, k in zip(rows, f)]
    h = [(r["high"] or r["close"]) * k for r, k in zip(rows, f)]
    l = [(r["low"] or r["close"]) * k for r, k in zip(rows, f)]
    cl = [r["adj_close"] for r in rows]
    return d, o, h, l, cl

def simulate(d, o, h, l, cl, sigs, stop):
    """Devuelve (operaciones, rentabilidad diaria por fecha). stop=None o 0.08."""
    idx = {x: i for i, x in enumerate(d)}
    buy_at, sell_at = set(), set()
    for s in sigs:
        i = idx.get(s["date"])
        if i is None or i + 1 >= len(d): continue
        (buy_at if s["signal"] == "buy" else sell_at).add(i + 1)   # se ejecuta en la apertura siguiente
    trades, daily = [], {}
    pos = None  # (entry_idx, entry_price)
    for t in range(len(d)):
        r = 0.0
        prev = cl[t - 1] if t else None
        if pos is not None and t in sell_at and t > pos[0]:
            x = o[t]; r = (x / prev) * (1 - COST) - 1
            trades.append((pos, t, x, "venta")); pos = None
        elif pos is not None and t > pos[0]:
            ep = pos[1]; lvl = ep * (1 - stop) if stop else None
            if stop and o[t] <= lvl:
                x = o[t]; r = (x / prev) * (1 - COST) - 1; trades.append((pos, t, x, "stop")); pos = None
            elif stop and l[t] <= lvl:
                x = lvl; r = (x / prev) * (1 - COST) - 1; trades.append((pos, t, x, "stop")); pos = None
            else:
                r = cl[t] / prev - 1
        if pos is None and t in buy_at and not (trades and trades[-1][1] == t and trades[-1][3] != "stop" and False):
            if not (trades and trades[-1][1] == t):   # no reentrar el mismo día en que se sale
                ep = o[t]; pos = (t, ep)
                lvl = ep * (1 - stop) if stop else None
                if stop and l[t] <= lvl:   # el stop salta el mismo día de la entrada
                    r = (1 + r) * ((1 - COST) * lvl / ep * (1 - COST)) - 1
                    trades.append((pos, t, lvl, "stop")); pos = None
                else:
                    r = (1 + r) * ((1 - COST) * cl[t] / ep) - 1
        daily[d[t]] = r
    if pos is not None:
        trades.append((pos, len(d) - 1, cl[-1], "abierta"))
    out = []
    for (ei, ep), xi, xp, why in trades:
        out.append({"entry": d[ei], "exit": d[xi], "days": xi - ei, "why": why,
                    "net": xp * (1 - COST) / (ep * (1 + COST)) - 1 if False else (xp * (1 - COST)) / (ep / (1 - COST)) - 1 if False else xp * (1 - COST) / (ep * (1 + COST)) - 1})
    return out, daily

def metrics(dates, rets):
    eq, peak, mdd, v = [], 1.0, 0.0, 1.0
    for r in rets:
        v *= 1 + r; peak = max(peak, v); mdd = min(mdd, v / peak - 1); eq.append(v)
    years = len(rets) / 252
    cagr = v ** (1 / years) - 1
    vol = statistics.pstdev(rets) * math.sqrt(252)
    mean = statistics.fmean(rets) * 252
    return {"total": v - 1, "cagr": cagr, "vol": vol, "sharpe": mean / vol if vol else 0, "mdd": mdd,
            "calmar": cagr / -mdd if mdd else 0}, eq

def window(dates, rets, a, b):
    v = 1.0
    for d, r in zip(dates, rets):
        if a <= d <= b: v *= 1 + r
    return v - 1

def worst_dd_period(dates, eq):
    peak, pk_d, best = 0, None, (0, None, None)
    for d, v in zip(dates, eq):
        if v > peak: peak, pk_d = v, d
        dd = v / peak - 1
        if dd < best[0]: best = (dd, pk_d, d)
    return best

insts = c.execute("SELECT id, ticker FROM instruments ORDER BY ticker").fetchall()
data, sigs_by = {}, defaultdict(list)
for s in c.execute("SELECT instrument_id, date, signal FROM signals WHERE strategy='macd_rsi_tendencia' AND version='1.0' ORDER BY date"):
    sigs_by[s["instrument_id"]].append(s)
for i in insts:
    data[i["id"]] = load(i["id"])

all_dates = sorted({x for v in data.values() for x in v[0]})
start = "2017-01-02"
all_dates = [x for x in all_dates if x >= start]

def portfolio(daily_by):
    rets = []
    for dt in all_dates:
        xs = [daily_by[k][dt] for k in daily_by if dt in daily_by[k]]
        rets.append(statistics.fmean(xs) if xs else 0.0)
    return rets

# comprar y mantener
bh = {}
for k, (d, o, h, l, cl) in data.items():
    bh[k] = {d[t]: (cl[t] / cl[t - 1] - 1 if t else 0.0) for t in range(len(d))}

results = {}
for name, stop in (("A sin stop", None), ("A con stop 8%", 0.08)):
    daily_by, trades = {}, []
    for k, v in data.items():
        tr, dl = simulate(*v, sigs_by[k], stop)
        for t in tr: t["k"] = k
        trades += tr; daily_by[k] = dl
    results[name] = (portfolio(daily_by), trades)
results["Comprar y mantener"] = (portfolio(bh), None)

print(f"Periodo: {all_dates[0]} -> {all_dates[-1]}  ({len(all_dates)} sesiones). Cartera: los 35 valores a partes iguales.\n")
hdr = f"{'':22}{'Total':>9}{'Anual':>8}{'Volat.':>8}{'Sharpe':>8}{'Caída máx':>11}{'Calmar':>8}"
print(hdr)
eqs = {}
for name, (rets, _) in results.items():
    m, eq = metrics(all_dates, rets); eqs[name] = eq
    print(f"{name:22}{m['total']:9.1%}{m['cagr']:8.1%}{m['vol']:8.1%}{m['sharpe']:8.2f}{m['mdd']:11.1%}{m['calmar']:8.2f}")

print("\nPeor caída de cada una (de máximo a mínimo):")
for name, eq in eqs.items():
    dd, a, b = worst_dd_period(all_dates, eq)
    print(f"  {name:22}{dd:8.1%}   {a} -> {b}")

print("\nCrisis concretas:")
crises = [("Covid (19-feb a 16-mar-2020)", "2020-02-19", "2020-03-16"),
          ("Covid completo (feb a oct-2020)", "2020-02-19", "2020-10-30"),
          ("2018 (ene a dic)", "2018-01-24", "2018-12-27"),
          ("2022 (ene a oct)", "2022-01-03", "2022-10-14")]
print(f"  {'':34}" + "".join(f"{n:>22}" for n in results))
for label, a, b in crises:
    print(f"  {label:34}" + "".join(f"{window(all_dates, results[n][0], a, b):22.1%}" for n in results))

print("\nRentabilidad por año:")
years = sorted({d[:4] for d in all_dates})
print("  " + f"{'Año':6}" + "".join(f"{n:>22}" for n in results))
for y in years:
    print("  " + f"{y:6}" + "".join(f"{window(all_dates, results[n][0], y + '-01-01', y + '-12-31'):22.1%}" for n in results))

print("\nOperaciones:")
for name in ("A sin stop", "A con stop 8%"):
    tr = results[name][1]; nets = [t["net"] for t in tr]
    stops = [t for t in tr if t["why"] == "stop"]
    print(f"  {name}: {len(tr)} ops | acierto {sum(n > 0 for n in nets)/len(nets):.1%} | media {statistics.fmean(nets):.2%} "
          f"| mediana {statistics.median(nets):.2%} | peor {min(nets):.1%} | mejor {max(nets):.1%} | stops {len(stops)}")
    big = sum(n < -0.08 for n in nets)
    print(f"     operaciones que pierden más del 8 %: {big}")

# entradas al azar: mismas duraciones, mismo valor, fechas al azar
print("\nComparación con entradas al azar (mismo valor, misma duración, 300 repeticiones), A sin stop:")
tr = results["A sin stop"][1]
actual = statistics.fmean(t["net"] for t in tr)
rnd = random.Random(42); means = []
for _ in range(300):
    vals = []
    for t in tr:
        d, o, h, l, cl = data[t["k"]]
        n = max(t["days"], 1)
        lo = next((i for i, x in enumerate(d) if x >= "2017-01-25"), 0)
        if len(d) - n - 1 <= lo: continue
        s = rnd.randint(lo, len(d) - n - 1)
        vals.append(o[s + n] * (1 - COST) / (o[s] * (1 + COST)) - 1)
    means.append(statistics.fmean(vals))
means.sort()
pct = sum(m < actual for m in means) / len(means)
print(f"  media estrategia {actual:.2%} | media al azar {statistics.fmean(means):.2%} "
      f"(90 % de los casos entre {means[15]:.2%} y {means[284]:.2%}) | la estrategia supera al {pct:.0%} de los azares")

half = [r * 0.5 for r in results["Comprar y mantener"][0]]
m, eq = metrics(all_dates, half)
print(f"\nReferencia: mitad invertida en comprar y mantener, mitad en liquidez (rebalanceo diario):")
print(f"  total {m['total']:.1%} | anual {m['cagr']:.1%} | volat. {m['vol']:.1%} | Sharpe {m['sharpe']:.2f} | caída máx {m['mdd']:.1%} | Calmar {m['calmar']:.2f}")
print(f"  Covid 19-feb a 16-mar-2020: {window(all_dates, half, '2020-02-19', '2020-03-16'):.1%}")
