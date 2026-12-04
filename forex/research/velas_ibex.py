"""Prueba de la hipótesis 'velas al revés' en el Ibex (reglas en velas_ibex_reglas.md, fijadas antes de mirar).

Uso, desde la raíz del repo y sobre una COPIA de la base del Ibex:
    PYTHONPATH=core/src:forex/src python forex/research/velas_ibex.py copia_market_data.db
Resultado (2026-12-04): hipótesis rechazada; ver forex/CLAUDE.md.
"""

import math, sqlite3, sys
from collections import defaultdict
from statistics import NormalDist
from forex_data.strategies import candles as cd
from trading_core.backtest import deflated_sharpe, stats

DB, START, SPLIT, COST = sys.argv[1], "2018-01-01", "2022-01-01", 0.001
c = sqlite3.connect(DB)
rows = c.execute(
    "SELECT instrument_id, date, open, high, low, close, adj_close FROM prices_best "
    "WHERE close > 0 AND adj_close > 0 ORDER BY instrument_id, date"
).fetchall()
data = defaultdict(list)
for i, d, o, h, lo, cl, adj in rows:
    f = adj / cl
    data[i].append((d[:10], o * f, h * f, lo * f, adj))
dates = sorted({x[0] for v in data.values() for x in v})
N = len(data)
PATTERNS = {
    "Envolvente": (cd.engulfing, True),
    "Estrellas": (cd.stars, True),
    "Martillo/estrella fugaz": (cd.hammers, True),
    "Qstick 8/8": (cd.qstick, False),
    "Momentum de cuerpos 14": (cd.body_momentum, False),
}


def weights(fn, reversal, sign, long_only):
    w = {}
    for i, bars in data.items():
        o, h, lo, cl = (list(x) for x in zip(*[b[1:] for b in bars]))
        s = fn(o, h, lo, cl)
        s = cd.hold(s) if reversal else s
        s = [sign * x for x in s]
        if long_only:
            s = [max(0.0, x) for x in s]
        own = dict(zip([b[0] for b in bars], s))
        cur, out = 0.0, []
        for d in dates:  # días sin dato de la acción: se mantiene la posición
            cur = own.get(d, cur)
            out.append(cur / N)
        w[i] = out
    return w


rets = {}
for i, bars in data.items():
    px = dict((b[0], b[4]) for b in bars)
    last, r = None, []
    for d in dates:
        p = px.get(d, last)
        r.append(p / last - 1 if last and p else 0.0)
        last = p
    rets[i] = r


def simulate(w, cost):
    T = len(dates)
    out = [0.0] * T
    held = {i: 0.0 for i in w}
    for t in range(T):
        new = {i: (w[i][t - 2] if t >= 2 else 0.0) for i in w}
        tc = sum(abs(new[i] - held[i]) for i in w) * cost
        held = new
        out[t] = sum(held[i] * rets[i][t] for i in w) - tc
    return out


t0 = next(t for t, d in enumerate(dates) if d >= START)
ts = next(t for t, d in enumerate(dates) if d >= SPLIT)


def dsh(r):
    mu = sum(r) / len(r)
    sd = math.sqrt(sum((x - mu) ** 2 for x in r) / len(r))
    return mu / sd if sd else 0.0


def run(cost, long_only):
    res = []
    for name, (fn, rev) in PATTERNS.items():
        for sign, lab in ((1, "clásico"), (-1, "INVERTIDO")):
            r = simulate(weights(fn, rev, sign, long_only), cost)[t0:]
            res.append((f"{name} · {lab}", r))
    return res


def report(title, res, decide):
    print(f"\n== {title}")
    trials = [dsh(r) for _, r in res]
    k = len(trials)
    mu = sum(trials) / k
    sd = math.sqrt(sum((x - mu) ** 2 for x in trials) / (k - 1))
    nd = NormalDist()
    e = 0.5772156649
    print(
        f"Listón de la suerte con {k} pruebas: Sharpe {sd * ((1 - e) * nd.inv_cdf(1 - 1 / k) + e * nd.inv_cdf(1 - 1 / (k * math.e))) * math.sqrt(252):.2f}"
    )
    print(f"{'':40s}{'Anual':>7s}{'Sharpe':>8s}{'Caída':>8s}{'Sh antes':>9s}{'Sh desp.':>9s}{'P.real':>8s}")
    split = ts - t0
    for name, r in sorted(res, key=lambda x: -(stats(x[1])["sharpe"] or -9)):
        a, i, o = stats(r), stats(r[:split]), stats(r[split:])
        p = deflated_sharpe(r, trials)
        print(
            f"{name:40s}{a['cagr'] * 100:6.1f}%{a['sharpe']:8.2f}{a['mdd'] * 100:7.1f}%{i['sharpe']:9.2f}{o['sharpe']:9.2f}{p * 100:7.0f}%"
        )


print(f"Ibex: {N} acciones, {dates[0]} -> {dates[-1]}; evaluado desde {START}, división {SPLIT}")
report("PRUEBA (largo y corto, costes 0,1 % por lado) — decide la hipótesis", run(COST, False), True)
report("Diagnóstico: largo y corto SIN costes", run(0.0, False), False)
report("Diagnóstico: solo en largo, con costes", run(COST, True), False)
