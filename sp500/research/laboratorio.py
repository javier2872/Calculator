"""Laboratorio de estrategias del S&P 500 (solo lectura, sobre una COPIA de la base). Fase 3, 2026-12-07.

REGLAS FIJADAS ANTES DE VER RESULTADOS (las del laboratorio del Ibex, adaptadas al S&P 500):
- Universo: composición HISTÓRICA. Un valor solo cuenta (y solo se puede comprar) mientras está en el índice y
  tiene precio. Si sale del índice, se vende. Cobertura de precios: 89 % de los días-valor (ver bitácora).
- Precios: cierre ajustado de IB (dividendos y splits), en USD. No hay máximo/mínimo, así que las reglas que los
  necesitan se calculan con cierres (Donchian, Supertrend, estocástico) o no se pueden probar (IBS, MFI, Chaikin).
  Los filtros de divisas y materias primas del Ibex tampoco (no hay esos datos en esta base).
- Ejecución: decisión al cierre de t, se opera al cierre de t+1, cuenta desde la rentabilidad de t+2.
- Costes de IB para EE. UU. (IBKR Pro, tarifa fija): 0,005 USD por acción, mínimo 1 USD y máximo el 1 % de la
  orden, más 2 pb de medio spread. Capital 5.000 € (en USD al EUR/USD inicial); 1 orden por valor y cambio.
  En las estrategias "por valor", el peso de cada valor es 1/N con N = valores del índice a fin del mes anterior
  (no se reequilibra a diario por pequeñas variaciones de N).
- Estrategia B (la del Ibex, versión 1.0): momentum 12-1 (10 mejores), filtro: índice a partes iguales sobre su
  media de 200 sesiones, control de volatilidad 15 % (60 sesiones), máximo 100 % invertido. Todo se decide a fin
  de mes (también la escala de volatilidad, como se acordó para el paper trading del Ibex).
- Datos: se excluye PARA (IB devolvió otro contrato) y se anulan 3 saltos falsos por splits (CMCSA 2017, RJF
  2021). Corrección hecha al revisar los datos, antes de sacar conclusiones.
- Elección con 2018-2021, validación con 2022-2026, evaluado desde 2018-01-01. Sharpe deflactado con N = número de
  estrategias probadas (sin contar las referencias).
- Referencias: SPY (el índice ponderado por capitalización) y el S&P 500 a partes iguales (todos los miembros).
- Resultado en euros: el capital está en USD; rentabilidad en EUR = (1 + r_USD) × EURUSD(t−1) / EURUSD(t) − 1.
  Dividendos: se cuentan brutos (la retención del 15 % con W-8BEN restaría ~0,2 % al año); sin impuestos.

Uso:  python research/laboratorio.py copia_sp500_data.db copia_fx_data.db     (necesita numpy)
"""

import math
import sqlite3
import sys
from datetime import date
from statistics import NormalDist

import numpy as np

FIJADO = "2026-12-07T20:40Z"  # reglas escritas antes de ejecutar nada con los datos
N01 = NormalDist()
CAPITAL_EUR = float(sys.argv[3]) if len(sys.argv) > 3 else 5000.0
SPREAD = 0.0002
PER_SHARE, MIN_ORDER, MAX_PCT = 0.005, 1.0, 0.01

c = sqlite3.connect(sys.argv[1])
fx = sqlite3.connect(sys.argv[2])
inst = c.execute(
    "SELECT DISTINCT i.id, i.ticker FROM instruments i JOIN prices_daily p ON p.instrument_id = i.id ORDER BY i.ticker"
).fetchall()
tick = [r[1] for r in inst]
K = len(inst)
idk = {r[0]: k for k, r in enumerate(inst)}
dates = [r[0] for r in c.execute("SELECT DISTINCT date FROM prices_daily ORDER BY date")]
T = len(dates)
di = {d: i for i, d in enumerate(dates)}
C = np.full((K, T), np.nan)
V = np.zeros((K, T))
for iid, d, p, v in c.execute("SELECT instrument_id, date, adj_close, volume FROM prices_daily WHERE adj_close > 0"):
    C[idk[iid], di[d]] = p
    V[idk[iid], di[d]] = v or 0
first = np.array([int(np.argmax(~np.isnan(C[k]))) for k in range(K)])
last = np.array([T - 1 - int(np.argmax(~np.isnan(C[k, ::-1]))) for k in range(K)])
for k in range(K):
    for t in range(first[k] + 1, T):
        if np.isnan(C[k, t]):
            C[k, t] = C[k, t - 1]
R = np.zeros((K, T))
R[:, 1:] = C[:, 1:] / C[:, :-1] - 1
R[~np.isfinite(R)] = 0
for k in range(K):
    R[k, : first[k] + 1] = 0
# Corrección de datos (revisada antes de las conclusiones, igual para todas las estrategias):
# saltos falsos de un día por splits mal ajustados en IB; PARA (2022-2025) trae precios de otro contrato.
for tk, d in (("CMCSA", "2017-02-17"), ("CMCSA", "2017-02-21"), ("RJF", "2021-09-22")):
    if tk in tick and d in di:
        R[tick.index(tk), di[d]] = 0
EXCLUDED = {"PARA"}
# miembro del índice en cada fecha (y con precio)
MEM = np.zeros((K, T), bool)
for iid, a, b in c.execute("SELECT instrument_id, start_date, end_date FROM index_membership"):
    if iid not in idk:
        continue
    k = idk[iid]
    for t, d in enumerate(dates):
        if a <= d and (b is None or d < b):
            MEM[k, t] = True
priced = np.zeros((K, T), bool)
for k in range(K):
    priced[k, first[k] : last[k] + 1] = True
alive = MEM & priced
for tk in EXCLUDED:
    if tk in tick:
        alive[tick.index(tk)] = False
nalive = alive.sum(0)
spy = dict(c.execute("SELECT date, adj_close FROM benchmark_daily WHERE symbol = 'SPY'"))
SPY = np.array([spy.get(d, np.nan) for d in dates], float)
for t in range(1, T):
    if np.isnan(SPY[t]):
        SPY[t] = SPY[t - 1]
fxr = dict(
    fx.execute(
        "SELECT d.date, d.close FROM fx_daily d JOIN fx_pairs p ON p.id = d.pair_id WHERE p.pair = 'EURUSD'"
    )
)
EURUSD = np.array([np.nan] * T)
lastfx = np.nan
for t, d in enumerate(dates):
    lastfx = fxr.get(d, lastfx)
    EURUSD[t] = lastfx
CAPITAL_USD = CAPITAL_EUR * EURUSD[np.isfinite(EURUSD)][0]


def roll_mean(A, n):
    out = np.full_like(A, np.nan)
    cs = np.cumsum(np.nan_to_num(A), axis=1)
    out[:, n - 1 :] = (cs[:, n - 1 :] - np.concatenate([np.zeros((A.shape[0], 1)), cs[:, :-n]], 1)) / n
    return out


def roll_ext(A, n, fn):
    out = np.full_like(A, np.nan)
    for t in range(n - 1, A.shape[1]):
        out[:, t] = fn(A[:, t - n + 1 : t + 1], 1)
    return out


def roll_std(A, n):
    m = roll_mean(A, n)
    m2 = roll_mean(A * A, n)
    return np.sqrt(np.maximum(m2 - m * m, 0))


def valid_after(A, n):
    for k in range(K):
        A[k, : first[k] + n - 1] = np.nan
    return A


def ema(A, n):
    out = np.full_like(A, np.nan)
    a = 2 / (n + 1)
    for k in range(K):
        f = first[k]
        if f + n > T:
            continue
        out[k, f + n - 1] = A[k, f : f + n].mean()
        for t in range(f + n, T):
            out[k, t] = out[k, t - 1] + a * (A[k, t] - out[k, t - 1])
    return out


def rsi(A, n):
    out = np.full_like(A, np.nan)
    for k in range(K):
        f = first[k]
        d = np.diff(A[k, f:])
        if len(d) <= n:
            continue
        g, lo = np.where(d > 0, d, 0), np.where(d < 0, -d, 0)
        ag, al = g[:n].mean(), lo[:n].mean()
        for i in range(n, len(d) + 1):
            if i > n:
                ag += (g[i - 1] - ag) / n
                al += (lo[i - 1] - al) / n
            out[k, f + i] = 100 if al == 0 else 100 - 100 / (1 + ag / al)
    return out


SMA5, SMA20 = valid_after(roll_mean(C, 5), 5), valid_after(roll_mean(C, 20), 20)
SMA50, SMA200 = valid_after(roll_mean(C, 50), 50), valid_after(roll_mean(C, 200), 200)
STD20 = valid_after(roll_std(C, 20), 20)
HI55, LO20 = valid_after(roll_ext(C, 55, np.max), 55), valid_after(roll_ext(C, 20, np.min), 20)
HI252 = valid_after(roll_ext(C, 252, np.max), 252)
HI14, LO14 = valid_after(roll_ext(C, 14, np.max), 14), valid_after(roll_ext(C, 14, np.min), 14)
MACD = ema(C, 12) - ema(C, 26)
SIG = np.full_like(MACD, np.nan)
for k in range(K):
    f = first[k] + 25
    if f + 9 > T:
        continue
    SIG[k, f + 8] = MACD[k, f : f + 9].mean()
    for t in range(f + 9, T):
        SIG[k, t] = SIG[k, t - 1] + 0.2 * (MACD[k, t] - SIG[k, t - 1])
HIST = MACD - SIG
RSI14, RSI2 = rsi(C, 14), rsi(C, 2)
STOCH = 100 * (C - LO14) / np.where(HI14 > LO14, HI14 - LO14, np.nan)
VOL50, VOL5 = valid_after(roll_mean(V, 50), 50), valid_after(roll_mean(V, 5), 5)
OBV = np.zeros((K, T))
for k in range(K):
    for t in range(first[k] + 1, T):
        OBV[k, t] = OBV[k, t - 1] + np.sign(C[k, t] - C[k, t - 1]) * V[k, t]
OBV50 = valid_after(roll_mean(OBV, 50), 50)
# Supertrend (10, 3) con cierres: rango verdadero = |cierre − cierre anterior|
ST = np.zeros((K, T))
for k in range(K):
    atr = None
    fu = fl = None
    tr_ = 1
    for t in range(first[k] + 1, T):
        tr = abs(C[k, t] - C[k, t - 1])
        if t - first[k] <= 10:
            atr = tr if atr is None else atr + (tr - atr) / (t - first[k])
            continue
        atr += (tr - atr) / 10
        bu, bl = C[k, t] + 3 * atr, C[k, t] - 3 * atr
        pfu, pfl = fu, fl
        fu = bu if pfu is None or bu < pfu or C[k, t - 1] > pfu else pfu
        fl = bl if pfl is None or bl > pfl or C[k, t - 1] < pfl else pfl
        if pfu is not None:
            if tr_ == -1 and C[k, t] > pfu:
                tr_ = 1
            elif tr_ == 1 and C[k, t] < pfl:
                tr_ = -1
        ST[k, t] = tr_
month_end = np.array([t < T - 1 and dates[t][:7] != dates[t + 1][:7] for t in range(T)])
wkno = [date.fromisoformat(d).isocalendar()[1] for d in dates]
week_end = np.array([t < T - 1 and wkno[t] != wkno[t + 1] for t in range(T)])
N_MONTH = np.zeros(T)  # miembros a fin del mes anterior (denominador de las estrategias por valor)
cur = max(int(nalive[0]), 1)
for t in range(T):
    N_MONTH[t] = cur
    if month_end[t]:
        cur = max(int(nalive[t]), 1)


# ---------------- motores ----------------
def stateful(entry, exit_):
    S = np.zeros((K, T))
    for k in range(K):
        h = 0
        for t in range(first[k], T):
            if not h and entry[k, t]:
                h = 1
            elif h and exit_[k, t]:
                h = 0
            S[k, t] = h
    return S


def sleeves(S):
    return np.where(alive, S, 0) / N_MONTH


def hold_monthly(S):
    out = np.zeros_like(S)
    cur_ = np.zeros(K)
    for t in range(T):
        if month_end[t]:
            cur_ = S[:, t]
        out[:, t] = cur_
    return np.where(alive, out, 0)


def ranked(score, n=10, when=month_end, eligible=None):
    W = np.zeros((K, T))
    cur_ = np.zeros(K)
    for t in range(T):
        if when[t]:
            s = score[:, t].copy()
            ok = np.isfinite(s) & alive[:, t]
            if eligible is not None:
                ok &= eligible[:, t]
            cur_ = np.zeros(K)
            if ok.sum() >= n:
                idx = np.argsort(-np.where(ok, s, -np.inf))[:n]
                cur_[idx] = 1 / n
        W[:, t] = np.where(alive[:, t], cur_, 0)  # si sale del índice a mitad de mes, se vende
    return W


def portfolio(W, capital_usd=None):
    """Pesos decididos al cierre de t; se opera al cierre de t+1; cuentan desde la rentabilidad de t+2.
    Costes de IB por orden (con mínimo) sobre el capital inicial; None = sin costes."""
    Wex = np.zeros_like(W)
    Wex[:, 2:] = W[:, :-2]
    r = (Wex * R).sum(0)
    dW = np.abs(np.diff(np.concatenate([np.zeros((K, 1)), Wex], 1), axis=1))
    if capital_usd is None:
        return r, Wex.sum(0), 0
    notional = dW * capital_usd
    traded = notional > 1e-6
    shares = np.where(traded, notional / np.where(C > 0, C, np.nan), 0)
    comm = np.where(traded, np.clip(PER_SHARE * np.nan_to_num(shares), MIN_ORDER, MAX_PCT * notional), 0)
    cost = (comm + SPREAD * notional).sum(0) / capital_usd
    return r - cost, Wex.sum(0), int(traded[:, np.arange(T) >= T18].sum())


T18 = next(t for t in range(T) if dates[t] >= "2018-01-01")
T22 = next(t for t in range(T) if dates[t] >= "2022-01-01")
EW = np.cumprod(1 + np.where(alive, R, 0).sum(0) / np.maximum(nalive, 1))  # S&P 500 a partes iguales
EW200 = np.full(T, np.nan)
for t in range(199, T):
    EW200[t] = EW[t - 199 : t + 1].mean()
SPY200 = np.full(T, np.nan)
for t in range(199, T):
    w = SPY[t - 199 : t + 1]
    if np.all(np.isfinite(w)):
        SPY200[t] = w.mean()


def gt(a, b):
    return np.nan_to_num(a, nan=-np.inf) > np.nan_to_num(b, nan=np.inf)


def lt(a, b):
    return np.nan_to_num(a, nan=np.inf) < np.nan_to_num(b, nan=-np.inf)


def nz(a):
    return np.nan_to_num(a)


# ---------------- catálogo (parámetros estándar, sin optimizar) ----------------
S = {}
S["Referencia · S&P 500 a partes iguales"] = ("ref", sleeves(np.ones((K, T))))
S["Tendencia · Media 200 (diaria)"] = ("tend", sleeves(gt(C, SMA200).astype(float)))
S["Tendencia · Cruce medias 50/200"] = ("tend", sleeves(gt(SMA50, SMA200).astype(float)))
S["Tendencia · Donchian 55/20 (cierres)"] = (
    "tend",
    sleeves(stateful(gt(C, np.roll(HI55, 1, 1)), lt(C, np.roll(LO20, 1, 1)))),
)
S["Tendencia · Supertrend 10,3 (cierres)"] = ("tend", sleeves((ST == 1).astype(float)))
S["Tendencia · MACD + RSI<70 (estrategia A)"] = (
    "tend",
    sleeves(stateful((nz(HIST) > 0) & (nz(np.roll(HIST, 1, 1)) <= 0) & lt(RSI14, 70), (nz(HIST) < 0))),
)
S["Tendencia · Momentum absoluto 12 meses"] = (
    "tend",
    hold_monthly((gt(C, np.roll(C, 252, 1)) * (np.arange(T) - first[:, None] >= 252)).astype(float)) / N_MONTH,
)
S["Reversión · RSI(2)<10 sobre media 200 (Connors)"] = (
    "rev",
    sleeves(stateful(lt(RSI2, 10) & gt(C, SMA200), gt(C, SMA5))),
)
S["Reversión · Bollinger 20,2 (banda inferior)"] = ("rev", sleeves(stateful(lt(C, SMA20 - 2 * STD20), gt(C, SMA20))))
S["Reversión · Estocástico 14 (cierres)"] = ("rev", sleeves(stateful(lt(STOCH, 20) & gt(C, SMA200), gt(STOCH, 80))))
S["Reversión · Semana perdedora (10 peores, semanal)"] = ("rev", ranked(-(C / np.roll(C, 5, 1) - 1), 10, week_end))
S["Volumen · OBV sobre su media 50"] = ("vol", sleeves(gt(OBV, OBV50).astype(float)))
S["Volumen · Prima de volumen alto (10, mensual)"] = ("vol", ranked(VOL5 / VOL50, 10))
mom121 = np.roll(C, 21, 1) / np.roll(C, 252, 1) - 1
for k in range(K):
    mom121[k, : first[k] + 252] = np.nan
relv = VOL50 / roll_mean(np.nan_to_num(VOL50), 252)
lowvol_vol = np.zeros((K, T), bool)
for t in range(T):
    m = np.isfinite(relv[:, t]) & alive[:, t]
    if m.sum() > 4:
        lowvol_vol[:, t] = m & (relv[:, t] <= np.nanmedian(relv[m, t]))
S["Volumen · Momentum con volumen bajo (Lee-Swaminathan)"] = ("vol", ranked(mom121, 10, eligible=lowvol_vol))
S["Ranking · Momentum 12-1 (10 mejores)"] = ("rank", ranked(mom121, 10))
mom61 = np.roll(C, 21, 1) / np.roll(C, 126, 1) - 1
for k in range(K):
    mom61[k, : first[k] + 126] = np.nan
S["Ranking · Momentum 6-1 (10 mejores)"] = ("rank", ranked(mom61, 10))
S["Ranking · Cerca del máximo de 52 semanas"] = ("rank", ranked(C / HI252, 10))
vol252 = np.full((K, T), np.nan)
for t in range(252, T):
    vol252[:, t] = R[:, t - 251 : t + 1].std(1)
for k in range(K):
    vol252[k, : first[k] + 252] = np.nan
S["Ranking · Baja volatilidad (10)"] = ("rank", ranked(-vol252, 10))
base = S["Ranking · Momentum 12-1 (10 mejores)"][1]


def monthly_switch(on):
    m = np.zeros(T)
    cur_ = 1
    for t in range(T):
        if month_end[t]:
            cur_ = 1 if (not np.isfinite(on[t]) or on[t]) else 0
        m[t] = cur_
    return m


f_ew = monthly_switch(np.where(np.isfinite(EW200), (EW > EW200).astype(float), np.nan))
f_spy = monthly_switch(np.where(np.isfinite(SPY200), (SPY > SPY200).astype(float), np.nan))
S["Filtro · Momentum solo si S&P a partes iguales > media 200"] = ("filt", base * f_ew)
S["Filtro · Momentum solo si SPY > media 200"] = ("filt", base * f_spy)
# Estrategia B: momentum + filtro (índice a partes iguales > media 200) + control de volatilidad 15 %, mensual
raw, _, _ = portfolio(base * f_ew, None)
scale = np.ones(T)
cur_s = 1.0
for t in range(T):
    if month_end[t] and t >= 60:
        w = raw[t - 59 : t + 1]
        sd = w.std() * math.sqrt(252)
        cur_s = min(1.0, 0.15 / sd) if sd > 0 else 1.0
    scale[t] = cur_s
S["Estrategia B · Momentum + filtro + volatilidad 15 %"] = ("B", base * f_ew * scale)


# ---------------- evaluación ----------------
def stats(r):
    v = np.cumprod(1 + r)
    sd = r.std()
    return dict(
        cagr=v[-1] ** (252 / len(r)) - 1,
        sharpe=(r.mean() / sd * math.sqrt(252) if sd else 0),
        mdd=(v / np.maximum.accumulate(v) - 1).min(),
    )


def idx_of(d):
    return next(t for t in range(T) if dates[t] >= d)


def to_eur(r):
    f = np.ones(T)
    f[1:] = EURUSD[:-1] / EURUSD[1:]
    f[~np.isfinite(f)] = 1
    return (1 + r) * f - 1


res = {}
for name, (fam, W) in S.items():
    r, ex, n_orders = portfolio(W, CAPITAL_USD)
    r0, _, _ = portfolio(W, None)
    res[name] = dict(
        fam=fam,
        r=r,
        r0=r0,
        ins=stats(r[T18:T22]),
        oos=stats(r[T22:]),
        all=stats(r[T18:]),
        eur=stats(to_eur(r)[T18:]),
        expo=ex[T18:].mean(),
        orders=n_orders / ((T - T18) / 252),
        gross=stats(r0[T18:])["sharpe"],
        covid=np.prod(1 + r[idx_of("2020-02-19") : idx_of("2020-03-24")]) - 1,
        y22=np.prod(1 + r[idx_of("2022-01-01") : idx_of("2023-01-01")]) - 1,
    )
spy_r = np.zeros(T)
spy_r[1:] = SPY[1:] / SPY[:-1] - 1
spy_r[~np.isfinite(spy_r)] = 0
res["Referencia · SPY (comprar y mantener)"] = dict(
    fam="ref",
    r=spy_r,
    r0=spy_r,
    ins=stats(spy_r[T18:T22]),
    oos=stats(spy_r[T22:]),
    all=stats(spy_r[T18:]),
    eur=stats(to_eur(spy_r)[T18:]),
    expo=1.0,
    orders=0,
    gross=stats(spy_r[T18:])["sharpe"],
    covid=np.prod(1 + spy_r[idx_of("2020-02-19") : idx_of("2020-03-24")]) - 1,
    y22=np.prod(1 + spy_r[idx_of("2022-01-01") : idx_of("2023-01-01")]) - 1,
)
names = [n for n in res if res[n]["fam"] != "ref"]
Ntr = len(names)
# varianza entre pruebas con los Sharpe SIN costes (si no, las que los costes hunden inflan el umbral; como en forex)
daily_sr = np.array([res[n]["r0"][T18:].mean() / res[n]["r0"][T18:].std() for n in names])
emc = 0.5772156649
sr0 = math.sqrt(daily_sr.var(ddof=1)) * (
    (1 - emc) * N01.inv_cdf(1 - 1 / Ntr) + emc * N01.inv_cdf(1 - 1 / (Ntr * math.e))
)


def dsr(r):
    r = r[T18:]
    n = len(r)
    sr = r.mean() / r.std()
    sk = ((r - r.mean()) ** 3).mean() / r.std() ** 3
    ku = ((r - r.mean()) ** 4).mean() / r.std() ** 4
    return N01.cdf((sr - sr0) * math.sqrt(n - 1) / math.sqrt(1 - sk * sr + (ku - 1) / 4 * sr * sr))


print(f"Reglas fijadas: {FIJADO}. Universo: {K} valores con precio; miembros por fecha: {int(nalive[T18])} (2018) "
      f"a {int(nalive[-1])} (hoy). Datos {dates[0]} → {dates[-1]}.")
print(f"Costes IB EE. UU. con {CAPITAL_EUR:,.0f} € (~{CAPITAL_USD:,.0f} USD): 0,005 USD/acción, mín. 1 USD, máx. 1 %, "
      "+2 pb de spread. Elección 2018-2021, validación 2022-2026.")
print(f"Estrategias probadas: {Ntr}. Sharpe anual que daría la mejor SOLO por suerte: {sr0 * math.sqrt(252):.2f}\n")
hdr = (f"{'':56}{'Anual$':>7}{'Anual€':>7}{'Sharpe':>7}{'SinCost':>8}{'CaídaMáx':>9}{'Covid':>7}{'2022':>7}"
       f"{'Invert':>7}{'Sh18-21':>8}{'Sh22-26':>8}{'Órd/año':>8}{'P.real':>7}")
print(hdr)
order = sorted(res, key=lambda n: (res[n]["fam"] != "ref", -res[n]["all"]["sharpe"]))
for n in order:
    x = res[n]
    a = x["all"]
    p = "" if x["fam"] == "ref" else f"{dsr(x['r']):6.0%}"
    print(
        f"{n[:56]:56}{a['cagr']:7.1%}{x['eur']['cagr']:7.1%}{a['sharpe']:7.2f}{x['gross']:8.2f}{a['mdd']:9.1%}"
        f"{x['covid']:7.1%}{x['y22']:7.1%}{x['expo']:7.0%}{x['ins']['sharpe']:8.2f}{x['oos']['sharpe']:8.2f}"
        f"{x['orders']:8.0f}{p:>7}"
    )
print("\nP.real = probabilidad de que el Sharpe supere lo que daría la suerte tras probarlas todas (>95 % convincente).")
ins_rank = sorted(names, key=lambda n: -res[n]["ins"]["sharpe"])
oos_rank = {n: i + 1 for i, n in enumerate(sorted(names, key=lambda n: -res[n]["oos"]["sharpe"]))}
print("\nLas 5 mejores en 2018-2021 y su puesto en 2022-2026:")
for i, n in enumerate(ins_rank[:5]):
    print(f"  {i + 1}. {n:56} -> puesto {oos_rank[n]} de {Ntr}")
ri = np.array([res[n]["ins"]["sharpe"] for n in names])
ro = np.array([res[n]["oos"]["sharpe"] for n in names])
print(f"Correlación de rangos entre periodos: {np.corrcoef(np.argsort(np.argsort(ri)), np.argsort(np.argsort(ro)))[0, 1]:+.2f}")
print("\n5.000 € desde 2018 (en euros, con costes), por año:")
for n in ("Referencia · SPY (comprar y mantener)", "Estrategia B · Momentum + filtro + volatilidad 15 %",
          "Ranking · Momentum 12-1 (10 mejores)", max(names, key=lambda n: res[n]["all"]["sharpe"])):
    re = to_eur(res[n]["r"])
    v, prev, out, yr = 5000.0, 5000.0, [], {}
    for t in range(T18, T):
        v *= 1 + re[t]
        yr[dates[t][:4]] = v
    for y, val in yr.items():
        out.append(f"{y} {val:,.0f} ({(val / prev - 1) * 100:+.0f}%)")
        prev = val
    print(f"  {n[:52]:52} " + " | ".join(out))
