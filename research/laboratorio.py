"""Laboratorio de estrategias para el Ibex 35 (solo lectura).
Elección en 2018-2021 (in-sample), validación en 2022-2026 (out-of-sample), Sharpe deflactado (López de Prado)
para corregir por el número de estrategias probadas (sesgo de minería de datos, Aronson)."""
import sqlite3, sys, math
import numpy as np
from statistics import NormalDist
N01 = NormalDist()
c = sqlite3.connect(sys.argv[1]); c.row_factory = sqlite3.Row
COST = 0.001
inst = c.execute("SELECT id, ticker FROM instruments ORDER BY ticker").fetchall()
tick = [r["ticker"] for r in inst]; K = len(inst); idk = {r["id"]: k for k, r in enumerate(inst)}
rows = c.execute("SELECT instrument_id, date, open, high, low, close, adj_close, volume FROM prices_best "
                 "WHERE adj_close>0 AND close>0").fetchall()
dates = sorted({r["date"] for r in rows}); T = len(dates); di = {d: i for i, d in enumerate(dates)}
C = np.full((K, T), np.nan); H = C.copy(); L = C.copy(); V = C.copy()
for r in rows:
    k, t = idk[r["instrument_id"]], di[r["date"]]; f = r["adj_close"] / r["close"]
    C[k, t] = r["adj_close"]; H[k, t] = (r["high"] or r["close"]) * f; L[k, t] = (r["low"] or r["close"]) * f
    V[k, t] = (r["volume"] or 0) / f   # volumen en acciones equivalentes (ajustado por splits/dividendos aprox.)
first = np.array([int(np.argmax(~np.isnan(C[k]))) for k in range(K)])
traded = ~np.isnan(C)
for A in (C, H, L):
    for k in range(K):
        for t in range(first[k] + 1, T):
            if np.isnan(A[k, t]): A[k, t] = A[k, t - 1]
V[np.isnan(V)] = 0
R = np.zeros((K, T)); R[:, 1:] = C[:, 1:] / C[:, :-1] - 1; R[~np.isfinite(R)] = 0
for k in range(K): R[k, :first[k] + 1] = 0
alive = np.array([[t >= first[k] for t in range(T)] for k in range(K)])
nalive = alive.sum(0)

def roll_mean(A, n):
    out = np.full_like(A, np.nan); cs = np.cumsum(np.nan_to_num(A), axis=1)
    out[:, n - 1:] = (cs[:, n - 1:] - np.concatenate([np.zeros((A.shape[0], 1)), cs[:, :-n]], 1)) / n
    return out
def roll_max(A, n):
    out = np.full_like(A, np.nan)
    for t in range(n - 1, A.shape[1]): out[:, t] = np.max(A[:, t - n + 1:t + 1], 1)
    return out
def roll_min(A, n):
    out = np.full_like(A, np.nan)
    for t in range(n - 1, A.shape[1]): out[:, t] = np.min(A[:, t - n + 1:t + 1], 1)
    return out
def roll_std(A, n):
    m = roll_mean(A, n); m2 = roll_mean(A * A, n); return np.sqrt(np.maximum(m2 - m * m, 0))
def ema(A, n):
    out = np.full_like(A, np.nan); a = 2 / (n + 1)
    for k in range(A.shape[0]):
        f = first[k]
        if f + n > A.shape[1]: continue
        out[k, f + n - 1] = A[k, f:f + n].mean()
        for t in range(f + n, A.shape[1]): out[k, t] = out[k, t - 1] + a * (A[k, t] - out[k, t - 1])
    return out
def rsi(A, n):
    out = np.full_like(A, np.nan)
    for k in range(A.shape[0]):
        f = first[k]; d = np.diff(A[k, f:]);
        if len(d) <= n: continue
        g = np.where(d > 0, d, 0); l = np.where(d < 0, -d, 0); ag, al = g[:n].mean(), l[:n].mean()
        for i in range(n, len(d) + 1):
            if i > n: ag += (g[i - 1] - ag) / n; al += (l[i - 1] - al) / n
            out[k, f + i] = 100 if al == 0 else 100 - 100 / (1 + ag / al)
    return out
# young stocks: invalidate indicator values before enough history
def valid_after(A, n):
    for k in range(K): A[k, :first[k] + n - 1] = np.nan
    return A
SMA5 = valid_after(roll_mean(C, 5), 5); SMA20 = valid_after(roll_mean(C, 20), 20); SMA50 = valid_after(roll_mean(C, 50), 50)
SMA200 = valid_after(roll_mean(C, 200), 200); STD20 = valid_after(roll_std(C, 20), 20)
HI55 = valid_after(roll_max(H, 55), 55); LO20 = valid_after(roll_min(L, 20), 20); HI252 = valid_after(roll_max(C, 252), 252)
HI14 = valid_after(roll_max(H, 14), 14); LO14 = valid_after(roll_min(L, 14), 14)
E12, E26 = ema(C, 12), ema(C, 26); MACD = E12 - E26
SIG = np.full_like(MACD, np.nan)
for k in range(K):
    f = first[k] + 25
    if f + 9 > T: continue
    SIG[k, f + 8] = MACD[k, f:f + 9].mean()
    for t in range(f + 9, T): SIG[k, t] = SIG[k, t - 1] + 0.2 * (MACD[k, t] - SIG[k, t - 1])
HIST = MACD - SIG
RSI14, RSI2 = rsi(C, 14), rsi(C, 2)
IBS = np.where(H > L, (C - L) / np.where(H > L, H - L, 1), 0.5)
STOCH = 100 * (C - LO14) / np.where(HI14 > LO14, HI14 - LO14, np.nan)
# volumen
VOL50 = valid_after(roll_mean(V, 50), 50); VOL5 = valid_after(roll_mean(V, 5), 5)
OBV = np.zeros((K, T))
for k in range(K):
    for t in range(first[k] + 1, T): OBV[k, t] = OBV[k, t - 1] + np.sign(C[k, t] - C[k, t - 1]) * V[k, t]
OBV50 = valid_after(roll_mean(OBV, 50), 50)
TP = (H + L + C) / 3; MF = TP * V
pos_mf = np.zeros((K, T)); neg_mf = np.zeros((K, T))
pos_mf[:, 1:] = np.where(TP[:, 1:] > TP[:, :-1], MF[:, 1:], 0); neg_mf[:, 1:] = np.where(TP[:, 1:] < TP[:, :-1], MF[:, 1:], 0)
P14, N14 = roll_mean(pos_mf, 14), roll_mean(neg_mf, 14); MFI = valid_after(100 - 100 / (1 + P14 / np.where(N14 > 0, N14, np.nan)), 15)
CLV = np.where(H > L, ((C - L) - (H - C)) / np.where(H > L, H - L, 1), 0)
CMF = valid_after(roll_mean(CLV * V, 20) / np.where(roll_mean(V, 20) > 0, roll_mean(V, 20), np.nan), 20)
ATR = np.full((K, T), np.nan); ST = np.zeros((K, T))
for k in range(K):
    atr = None; fu = fl = None; tr_ = 1
    for t in range(first[k] + 1, T):
        tr = max(H[k, t] - L[k, t], abs(H[k, t] - C[k, t - 1]), abs(L[k, t] - C[k, t - 1]))
        if t - first[k] <= 10:
            atr = tr if atr is None else atr + (tr - atr) / (t - first[k]); continue
        atr += (tr - atr) / 10; hl2 = (H[k, t] + L[k, t]) / 2; bu, bl = hl2 + 3 * atr, hl2 - 3 * atr
        pfu, pfl = fu, fl
        fu = bu if pfu is None or bu < pfu or C[k, t - 1] > pfu else pfu
        fl = bl if pfl is None or bl > pfl or C[k, t - 1] < pfl else pfl
        if pfu is not None:
            if tr_ == -1 and C[k, t] > pfu: tr_ = 1
            elif tr_ == 1 and C[k, t] < pfl: tr_ = -1
        ST[k, t] = tr_
month_end = np.array([t < T - 1 and dates[t][:7] != dates[t + 1][:7] for t in range(T)])
from datetime import date
wkno = [date.fromisoformat(d).isocalendar()[1] for d in dates]
week_end = np.array([t < T - 1 and wkno[t] != wkno[t + 1] for t in range(T)])

# ---------- motores ----------
def stateful(entry, exit_):
    """Estado por valor: entra cuando entry, sale cuando exit_. Devuelve matriz 0/1 decidida al cierre de t."""
    S = np.zeros((K, T))
    for k in range(K):
        h = 0
        for t in range(first[k], T):
            e, x = entry[k, t], exit_[k, t]
            if not h and e: h = 1
            elif h and x: h = 0
            S[k, t] = h
    return S
def sleeves(S):
    return np.where(alive, S, 0) / np.maximum(nalive, 1)
def hold_monthly(S):
    out = np.zeros_like(S); cur = np.zeros(K)
    for t in range(T):
        if month_end[t]: cur = S[:, t]
        out[:, t] = cur
    return out
def ranked(score, n=10, when=month_end, eligible=None):
    """Cada fecha de rebalanceo compra los n de mayor puntuación, a partes iguales."""
    W = np.zeros((K, T)); cur = np.zeros(K)
    for t in range(T):
        if when[t]:
            s = score[:, t].copy(); ok = np.isfinite(s) & alive[:, t]
            if eligible is not None: ok &= eligible[:, t]
            cur = np.zeros(K)
            if ok.sum() >= n:
                idx = np.argsort(-np.where(ok, s, -np.inf))[:n]; cur[idx] = 1 / n
        W[:, t] = cur
    return W
def portfolio(W):
    """Pesos decididos al cierre de t; se opera al cierre de t+1; cuentan desde la rentabilidad de t+2."""
    Wex = np.zeros_like(W); Wex[:, 2:] = W[:, :-2]
    r = (Wex * R).sum(0)
    turn = np.abs(np.diff(np.concatenate([np.zeros((K, 1)), Wex], 1), axis=1)).sum(0)
    return r - turn * COST, Wex.sum(0)

# ---------- factores externos ----------
def series(rows_):
    out = np.full(T, np.nan); obs = sorted(rows_); j = 0; last = np.nan
    for t, d in enumerate(dates):
        while j < len(obs) and obs[j][0] < d: last = obs[j][1]; j += 1
        out[t] = last
    return out
EXT = {}
for p in ("EURUSD", "EURJPY"):
    EXT[p] = series([(r["date"], r["close"]) for r in c.execute(
        "SELECT d.date, d.close FROM fx_daily d JOIN fx_pairs p ON p.id=d.pair_id WHERE p.pair=? AND d.close>0", (p,))])
for code, nm in (("BRENT", "BRENT"), ("GOLD", "ORO"), ("GAS_HENRY_HUB", "GAS_EEUU")):
    EXT[nm] = series([(r["date"], r["value"]) for r in c.execute(
        "SELECT o.date, o.value FROM macro_observations o JOIN macro_series s ON s.id=o.series_id WHERE s.code=? AND o.value>0", (code,))])
def sma1(x, n):
    out = np.full(T, np.nan); cs = np.nancumsum(np.nan_to_num(x))
    for t in range(n - 1, T):
        w = x[t - n + 1:t + 1]
        if np.all(np.isfinite(w)): out[t] = w.mean()
    return out
IDX = np.cumprod(1 + np.where(alive, R, 0).sum(0) / np.maximum(nalive, 1))   # Ibex a partes iguales
IDX200 = sma1(IDX, 200)

# ---------- catálogo de estrategias (parámetros estándar, sin optimizar) ----------
gt = lambda a, b: np.nan_to_num(a, nan=-np.inf) > np.nan_to_num(b, nan=np.inf)
lt = lambda a, b: np.nan_to_num(a, nan=np.inf) < np.nan_to_num(b, nan=-np.inf)
nz = lambda a: np.nan_to_num(a)
S = {}
S["Referencia · Comprar y mantener"] = ("ref", sleeves(np.ones((K, T))))
# Tendencia por valor
S["Tendencia · Media 200 (diaria)"] = ("tend", sleeves(gt(C, SMA200).astype(float)))
S["Tendencia · Cruce medias 50/200"] = ("tend", sleeves(gt(SMA50, SMA200).astype(float)))
S["Tendencia · Donchian/Tortugas 55/20"] = ("tend", sleeves(stateful(gt(C, np.roll(HI55, 1, 1)), lt(C, np.roll(LO20, 1, 1)))))
S["Tendencia · Supertrend (10,3)"] = ("tend", sleeves((ST == 1).astype(float)))
S["Tendencia · MACD + RSI<70 (tu estrategia A)"] = ("tend", sleeves(stateful((nz(HIST) > 0) & (nz(np.roll(HIST, 1, 1)) <= 0) & lt(RSI14, 70), (nz(HIST) < 0))))
S["Tendencia · Momentum absoluto 12 meses"] = ("tend", sleeves(hold_monthly(gt(C, np.roll(C, 252, 1)) * (np.arange(T) - first[:, None] >= 252))))
# Reversión / osciladores
S["Reversión · RSI(2)<10 sobre media 200 (Connors)"] = ("rev", sleeves(stateful(lt(RSI2, 10) & gt(C, SMA200), gt(C, SMA5))))
S["Reversión · Bollinger 20,2 (banda inferior)"] = ("rev", sleeves(stateful(lt(C, SMA20 - 2 * STD20), gt(C, SMA20))))
S["Reversión · IBS<0,2 (cierre cerca del mínimo)"] = ("rev", sleeves(stateful(lt(IBS, 0.2) & gt(C, SMA200), gt(IBS, 0.7))))
S["Reversión · Estocástico 14 (<20 entra, >80 sale)"] = ("rev", sleeves(stateful(lt(STOCH, 20) & gt(C, SMA200), gt(STOCH, 80))))
S["Reversión · Semana perdedora (10 peores, semanal)"] = ("rev", ranked(-(C / np.roll(C, 5, 1) - 1), 10, week_end))
# Volumen
S["Volumen · OBV sobre su media 50"] = ("vol", sleeves(gt(OBV, OBV50).astype(float)))
S["Volumen · Chaikin Money Flow 20 > 0"] = ("vol", sleeves(gt(CMF, 0).astype(float)))
S["Volumen · MFI 14 (<20 entra, >80 sale)"] = ("vol", sleeves(stateful(lt(MFI, 20), gt(MFI, 80))))
S["Volumen · Prima de volumen alto (10, mensual)"] = ("vol", ranked(VOL5 / VOL50, 10))
mom121 = C / np.roll(C, 252, 1) * np.roll(C, 21, 1) / C * 0 + np.roll(C, 21, 1) / np.roll(C, 252, 1) - 1
for k in range(K): mom121[k, :first[k] + 252] = np.nan
turnover = VOL50 / np.where(alive, 1, np.nan)
lowvol_vol = np.zeros((K, T), bool)
for t in range(T):
    m = np.isfinite(turnover[:, t]) & alive[:, t]
    if m.sum() > 4:
        rel = VOL50[:, t] / np.nanmean(VOL50[:, max(0, t - 252):t + 1], 1)   # volumen relativo a su propio año
        med = np.nanmedian(rel[m]); lowvol_vol[:, t] = m & (rel <= med)
S["Volumen · Momentum con volumen bajo (Lee-Swaminathan)"] = ("vol", ranked(mom121, 10, eligible=lowvol_vol))
# Rankings entre acciones
S["Ranking · Momentum 12-1 (10 mejores)"] = ("rank", ranked(mom121, 10))
mom61 = np.roll(C, 21, 1) / np.roll(C, 126, 1) - 1
for k in range(K): mom61[k, :first[k] + 126] = np.nan
S["Ranking · Momentum 6-1 (10 mejores)"] = ("rank", ranked(mom61, 10))
S["Ranking · Cerca del máximo de 52 semanas"] = ("rank", ranked(C / HI252, 10))
vol252 = np.full((K, T), np.nan)
for t in range(252, T): vol252[:, t] = R[:, t - 251:t + 1].std(1)
for k in range(K): vol252[k, :first[k] + 252] = np.nan
S["Ranking · Baja volatilidad (10)"] = ("rank", ranked(-vol252, 10))
# Filtros de divisas/materias primas sobre el momentum 12-1 (liquidez si el filtro está apagado)
base = S["Ranking · Momentum 12-1 (10 mejores)"][1]
def filt(on):
    m = np.zeros(T); cur = 1
    for t in range(T):
        if month_end[t]: cur = 1 if (not np.isfinite(on[t]) or on[t]) else 0
        m[t] = cur
    return base * m
for nm, x in (("Ibex a partes iguales", IDX), ("EUR/USD", EXT["EURUSD"]), ("EUR/JPY", EXT["EURJPY"]),
              ("Petróleo Brent", EXT["BRENT"]), ("Oro (desde 2020)", EXT["ORO"])):
    s200 = IDX200 if nm.startswith("Ibex") else sma1(x, 200)
    on = np.where(np.isfinite(s200), (x > s200).astype(float), np.nan)
    S[f"Filtro · Momentum solo si {nm} > media 200"] = ("filt", filt(on))

# ---------- evaluación ----------
def idx_of(d): return next(t for t in range(T) if dates[t] >= d)
t18, t22 = idx_of("2018-01-01"), idx_of("2022-01-01")
def stats(r):
    v = np.cumprod(1 + r); mdd = (v / np.maximum.accumulate(v) - 1).min(); sd = r.std()
    return dict(cagr=v[-1] ** (252 / len(r)) - 1, sharpe=(r.mean() / sd * math.sqrt(252) if sd else 0), mdd=mdd)
res = {}
for name, (fam, W) in S.items():
    r, ex = portfolio(W)
    res[name] = dict(fam=fam, r=r, ins=stats(r[t18:t22]), oos=stats(r[t22:]), all=stats(r[t18:]), expo=ex[t18:].mean(),
                     covid=np.prod(1 + r[idx_of("2020-02-19"):idx_of("2020-03-17")]) - 1)
# Sharpe deflactado (Bailey y López de Prado, 2014) sobre todo 2018-2026, con N = número de estrategias probadas
names = [n for n in res if res[n]["fam"] != "ref"]; Ntr = len(names)
daily_sr = np.array([res[n]["r"][t18:].mean() / res[n]["r"][t18:].std() for n in names])
var_sr = daily_sr.var(ddof=1); emc = 0.5772156649
sr0 = math.sqrt(var_sr) * ((1 - emc) * N01.inv_cdf(1 - 1 / Ntr) + emc * N01.inv_cdf(1 - 1 / (Ntr * math.e)))
def dsr(r):
    r = r[t18:]; n = len(r); sr = r.mean() / r.std(); sk = ((r - r.mean()) ** 3).mean() / r.std() ** 3
    ku = ((r - r.mean()) ** 4).mean() / r.std() ** 4
    return N01.cdf((sr - sr0) * math.sqrt(n - 1) / math.sqrt(1 - sk * sr + (ku - 1) / 4 * sr * sr))
bh = res["Referencia · Comprar y mantener"]
print(f"Universo: {K} valores. Elección 2018-2021 · validación 2022-2026 · costes 0,1 % por lado · se opera al cierre del día siguiente.")
print(f"Estrategias probadas: {Ntr}. Umbral de Sharpe anual que daría el mejor de {Ntr} intentos SOLO por suerte: {sr0*math.sqrt(252):.2f}\n")
hdr = f"{'':54}{'Anual':>7}{'Sharpe':>7}{'CaídaMáx':>9}{'Covid':>7}{'Invert.':>8}{'Sh 18-21':>9}{'Sh 22-26':>9}{'Prob. real':>11}"
print(hdr)
order = sorted(res, key=lambda n: (n != "Referencia · Comprar y mantener", -res[n]["ins"]["sharpe"]))
for n in order:
    x = res[n]; a = x["all"]
    p = "" if x["fam"] == "ref" else f"{dsr(x['r']):10.0%}"
    print(f"{n:54}{a['cagr']:7.1%}{a['sharpe']:7.2f}{a['mdd']:9.1%}{x['covid']:7.1%}{x['expo']:8.0%}{x['ins']['sharpe']:9.2f}{x['oos']['sharpe']:9.2f}{p:>11}")
print("\n'Prob. real' = probabilidad de que el Sharpe supere lo que daría la suerte tras probar todas (Sharpe deflactado). >95 % = convincente.")
# ranking in-sample -> out-of-sample
ins_rank = sorted(names, key=lambda n: -res[n]["ins"]["sharpe"])
oos_rank = {n: i + 1 for i, n in enumerate(sorted(names, key=lambda n: -res[n]["oos"]["sharpe"]))}
print("\nLas 5 mejores en 2018-2021 y su puesto en 2022-2026 (¿se mantiene lo elegido con el pasado?):")
for i, n in enumerate(ins_rank[:5]):
    print(f"  {i+1}. {n:54} -> puesto {oos_rank[n]} de {Ntr}")
ri = np.array([res[n]["ins"]["sharpe"] for n in names]); ro = np.array([res[n]["oos"]["sharpe"] for n in names])
print(f"Correlación de rangos entre ambos periodos: {np.corrcoef(np.argsort(np.argsort(ri)), np.argsort(np.argsort(ro)))[0,1]:+.2f}")

# ---------- volumen frente a materias primas y divisas ----------
print("\nVOLUMEN · ¿Se dispara el volumen de las acciones los días de grandes movimientos de materias primas y divisas?")
print("   Volumen del día / su media de 50 sesiones; días 'grandes' = movimiento del factor mayor de 2 desviaciones típicas.")
relv = V / np.where(VOL50 > 0, np.roll(VOL50, 1, 1), np.nan)
groups = {"Repsol (REP)": ["REP"], "Bancos": ["SAN", "BBVA", "CABK", "SAB", "BKT", "UNI"],
          "Eléctricas/gas": ["IBE", "ELE", "NTGY", "ENG", "RED"], "Todo el Ibex": tick}
for fac in ("BRENT", "GAS_EEUU", "ORO", "EURUSD", "EURJPY"):
    x = EXT[fac]; fr = np.zeros(T); fr[1:] = x[1:] / x[:-1] - 1; fr[~np.isfinite(fr)] = 0
    m = (np.arange(T) >= t18) & (fr != 0); sd = fr[m].std(); big = m & (np.abs(fr) > 2 * sd); norm = m & ~big
    line = []
    for g, tks in groups.items():
        ks = [tick.index(t) for t in tks]; a = relv[ks][:, big]; b = relv[ks][:, norm]
        line.append(f"{g} {np.nanmedian(a)/np.nanmedian(b):.2f}x")
    print(f"   {fac:9} ({big.sum():3d} días grandes): " + " · ".join(line))
print("   (1,00x = igual que un día normal; 1,30x = un 30 % más de volumen)")
