"""Laboratorio de estrategias de divisas (solo lectura). 10 pares entre EUR, USD, GBP, JPY y CNH.
Largo y corto simétricos. Decisión al cierre de t, se opera al cierre de t+1. Costes por lado: 0,02 % (0,03 % con CNH).
Sin carry (faltan tipos de GBP, JPY y CNY), salvo una prueba específica en EUR/USD con BCE y Fed."""
import sys, math, sqlite3
import numpy as np
from statistics import NormalDist
c = sqlite3.connect(sys.argv[1])
raw = {}
for p in ("EURUSD", "EURGBP", "EURJPY", "EURCNH"):
    raw[p] = dict(c.execute("SELECT d.date, d.close FROM fx_daily d JOIN fx_pairs x ON x.id=d.pair_id WHERE x.pair=? AND d.close>0", (p,)).fetchall())
dates = sorted(set.intersection(*[set(v) for v in raw.values()])); T = len(dates)
E = {p: np.array([raw[p][d] for d in dates]) for p in raw}
P = dict(EURUSD=E["EURUSD"], EURGBP=E["EURGBP"], EURJPY=E["EURJPY"], EURCNH=E["EURCNH"],
         GBPUSD=E["EURUSD"]/E["EURGBP"], USDJPY=E["EURJPY"]/E["EURUSD"], GBPJPY=E["EURJPY"]/E["EURGBP"],
         USDCNH=E["EURCNH"]/E["EURUSD"], CNHJPY=E["EURJPY"]/E["EURCNH"], GBPCNH=E["EURCNH"]/E["EURGBP"])
pairs = list(P); K = len(pairs)
C = np.array([P[p] for p in pairs])
R = np.zeros((K, T)); R[:, 1:] = C[:, 1:] / C[:, :-1] - 1
cost = np.array([0.0003 if "CNH" in p else 0.0002 for p in pairs])
month_end = np.array([t < T-1 and dates[t][:7] != dates[t+1][:7] for t in range(T)])
def roll(f, A, n):
    out = np.full_like(A, np.nan)
    for t in range(n-1, A.shape[1]): out[:, t] = f(A[:, t-n+1:t+1], axis=1)
    return out
SMA = {n: roll(np.mean, C, n) for n in (5, 20, 25, 50, 200)}
STD20 = roll(np.std, C, 20)
HI = {n: roll(np.max, C, n) for n in (9, 14, 20, 26, 52, 55)}; LO = {n: roll(np.min, C, n) for n in (9, 14, 20, 26, 52, 55)}
def ema(A, n):
    out = np.full_like(A, np.nan); a = 2/(n+1); out[:, n-1] = A[:, :n].mean(1)
    for t in range(n, A.shape[1]): out[:, t] = out[:, t-1] + a*(A[:, t]-out[:, t-1])
    return out
MACD = ema(C, 12) - ema(C, 26); SIG = np.full_like(MACD, np.nan); SIG[:, 33] = MACD[:, 25:34].mean(1)
for t in range(34, T): SIG[:, t] = SIG[:, t-1] + 0.2*(MACD[:, t]-SIG[:, t-1])
HIST = MACD - SIG
def rsi(n):
    out = np.full((K, T), np.nan); d = np.diff(C, axis=1); g = np.where(d > 0, d, 0); l = np.where(d < 0, -d, 0)
    ag, al = g[:, :n].mean(1), l[:, :n].mean(1)
    for i in range(n, T):
        if i > n: ag += (g[:, i-1]-ag)/n; al += (l[:, i-1]-al)/n
        out[:, i] = np.where(al == 0, 100, 100 - 100/(1 + ag/np.where(al == 0, 1, al)))
    return out
RSI14, RSI2 = rsi(14), rsi(2)
STOCH = 100*(C - LO[14])/np.where(HI[14] > LO[14], HI[14]-LO[14], np.nan)
# Supertrend y KAMA sobre cierres
ATR = roll(np.mean, np.abs(np.concatenate([np.zeros((K, 1)), np.diff(C, axis=1)], 1)), 10)
STt = np.zeros((K, T))
for k in range(K):
    fu = fl = None; tr = 1
    for t in range(10, T):
        bu, bl = C[k, t] + 3*ATR[k, t], C[k, t] - 3*ATR[k, t]; pfu, pfl = fu, fl
        fu = bu if pfu is None or bu < pfu or C[k, t-1] > pfu else pfu
        fl = bl if pfl is None or bl > pfl or C[k, t-1] < pfl else pfl
        if pfu is not None:
            if tr == -1 and C[k, t] > pfu: tr = 1
            elif tr == 1 and C[k, t] < pfl: tr = -1
        STt[k, t] = tr
KAMA = np.full((K, T), np.nan); fs, ss = 2/3, 2/31
for k in range(K):
    KAMA[k, 10] = C[k, 10]
    for t in range(11, T):
        ch = abs(C[k, t]-C[k, t-10]); v = np.abs(np.diff(C[k, t-10:t+1])).sum(); sc = ((ch/v if v else 0)*(fs-ss)+ss)**2
        KAMA[k, t] = KAMA[k, t-1] + sc*(C[k, t]-KAMA[k, t-1])
TEN, KIJ = (HI[9]+LO[9])/2, (HI[26]+LO[26])/2; SPA, SPB = np.roll((TEN+KIJ)/2, 26, 1), np.roll((HI[52]+LO[52])/2, 26, 1)
TOP, BOT = np.fmax(SPA, SPB), np.fmin(SPA, SPB)
lag = lambda A: np.roll(A, 1, 1)
gt = lambda a, b: np.nan_to_num(a, nan=-np.inf) > np.nan_to_num(b, nan=np.inf)
lt = lambda a, b: np.nan_to_num(a, nan=np.inf) < np.nan_to_num(b, nan=-np.inf)
def state(le, lx, se, sx):
    """Posición +1/0/−1 por par: entra largo con le, sale con lx; entra corto con se, sale con sx."""
    S = np.zeros((K, T))
    for k in range(K):
        pos = 0
        for t in range(T):
            if pos == 1 and lx[k, t]: pos = 0
            elif pos == -1 and sx[k, t]: pos = 0
            if pos == 0:
                if le[k, t]: pos = 1
                elif se[k, t]: pos = -1
            S[k, t] = pos
    return S
def monthly(S):
    out = np.zeros_like(S); cur = np.zeros(K)
    for t in range(T):
        if month_end[t]: cur = S[:, t]
        out[:, t] = cur
    return out
z = lambda A: np.zeros_like(A, bool)
STRAT = {}
def add(fam, name, S, long_only=False):
    S = np.where(S > 0, S, 0) if long_only else S
    STRAT[f"{fam} · {name}"] = (fam, S / K)
# --- tendencia (largo y corto)
add("Tendencia", "Media 200", np.where(np.isfinite(SMA[200]), np.sign(C - SMA[200]), 0))
add("Tendencia", "Cruce medias 50/200", np.where(np.isfinite(SMA[200]), np.sign(SMA[50] - SMA[200]), 0))
add("Tendencia", "Hilpisch: cruce 42/252", np.where(np.isfinite(roll(np.mean, C, 252)), np.sign(roll(np.mean, C, 42) - roll(np.mean, C, 252)), 0))
add("Tendencia", "Donchian/Tortugas 55/20", state(gt(C, lag(HI[55])), lt(C, lag(LO[20])), lt(C, lag(LO[55])), gt(C, lag(HI[20]))))
add("Tendencia", "MACD 12/26/9 (cruce)", np.where(np.isfinite(HIST), np.sign(HIST), 0))
add("Tendencia", "Supertrend (10,3)", STt)
add("Tendencia", "KAMA 10 (pendiente)", state(gt(KAMA, lag(KAMA)*1.0002), lt(KAMA, lag(KAMA)), lt(KAMA, lag(KAMA)*0.9998), gt(KAMA, lag(KAMA))))
add("Tendencia", "Ichimoku (sobre/bajo la nube)", state(gt(C, TOP) & gt(TEN, KIJ), lt(C, BOT) | lt(TEN, KIJ), lt(C, BOT) & lt(TEN, KIJ), gt(C, TOP) | gt(TEN, KIJ)))
for n, lbl in ((252, "12 meses"), (63, "3 meses"), (21, "1 mes")):
    m = np.full((K, T), np.nan); m[:, n:] = C[:, n:] / C[:, :-n] - 1
    add("Tendencia", f"Momentum absoluto {lbl} (Moskowitz)", monthly(np.where(np.isfinite(m), np.sign(m), 0)))
# --- reversión / osciladores (largo y corto)
add("Reversión", "RSI 14 (<30 compra, >70 vende, sale en 50)", state(lt(RSI14, 30), gt(RSI14, 50), gt(RSI14, 70), lt(RSI14, 50)))
add("Reversión", "Connors RSI(2) con media 200", state(lt(RSI2, 10) & gt(C, SMA[200]), gt(C, SMA[5]), gt(RSI2, 90) & lt(C, SMA[200]), lt(C, SMA[5])))
add("Reversión", "Bollinger 20,2 (vuelta a la media)", state(lt(C, SMA[20]-2*STD20), gt(C, SMA[20]), gt(C, SMA[20]+2*STD20), lt(C, SMA[20])))
add("Reversión", "Estocástico 14 (<20 / >80)", state(lt(STOCH, 20), gt(STOCH, 50), gt(STOCH, 80), lt(STOCH, 50)))
add("Reversión", "Hilpisch: 1 % lejos de la media 25", state(lt(C, SMA[25]*0.99), gt(C, SMA[25]), gt(C, SMA[25]*1.01), lt(C, SMA[25])))
add("Reversión", "Semana perdedora/ganadora (contrario, semanal)", None if False else
    (lambda: (lambda m5: np.where(np.isfinite(m5), -np.sign(m5), 0))(np.concatenate([np.full((K, 5), np.nan), C[:, 5:]/C[:, :-5]-1], 1)))())
# --- solo largo (referencia para comparar con el Ibex)
add("Solo largo", "Media 200", np.where(np.isfinite(SMA[200]), np.sign(C - SMA[200]), 0), long_only=True)
add("Solo largo", "Momentum absoluto 12 meses", STRAT["Tendencia · Momentum absoluto 12 meses (Moskowitz)"][1]*K, long_only=True)
# --- rankings entre monedas (momentum de divisas y reversión entre monedas)
cur = ["EUR", "USD", "GBP", "JPY", "CNH"]
V = np.array([np.ones(T), 1/E["EURUSD"], 1/E["EURGBP"], 1/E["EURJPY"], 1/E["EURCNH"]])   # valor de cada moneda en EUR
RC = np.zeros_like(V); RC[:, 1:] = V[:, 1:]/V[:, :-1] - 1
def cs_strategy(lb, skip, contrarian=False):
    W = np.zeros((5, T)); w = np.zeros(5)
    for t in range(T):
        if month_end[t] and t >= lb:
            s = V[:, t-skip]/V[:, t-lb] - 1; o = np.argsort(s); w = np.zeros(5)
            hi, lo = (o[0], o[-1]) if contrarian else (o[-1], o[0]); w[hi], w[lo] = 0.5, -0.5
        W[:, t] = w
    return W
CS = {"Ranking monedas · Momentum 12-1 (larga la más fuerte, corta la más débil)": cs_strategy(252, 21),
      "Ranking monedas · Momentum 3 meses": cs_strategy(63, 0),
      "Ranking monedas · Reversión 1 mes (contrario)": cs_strategy(21, 0, contrarian=True)}
# --- carry en EUR/USD: largo EUR si el tipo del BCE supera al de la Fed (y al revés), con el diferencial cobrado/pagado
def mseries(code):
    obs = sorted(c.execute("SELECT o.date, o.value FROM macro_observations o JOIN macro_series s ON s.id=o.series_id WHERE s.code=?", (code,)).fetchall())
    out = np.full(T, np.nan); j = 0; last = np.nan
    for t, d in enumerate(dates):
        while j < len(obs) and obs[j][0] < d: last = obs[j][1]; j += 1
        out[t] = last
    return out
ecb, fed = mseries("ECB_DFR"), mseries("FED_FUNDS")
diff = (ecb - fed) / 100   # anual
iu = pairs.index("EURUSD")
# ---------- motor ----------
def run(W, costs=cost, carry_k=None, cs=False):
    Wex = np.zeros_like(W); Wex[:, 2:] = W[:, :-2]
    Rm = RC if cs else R; cst = 0.0002 if cs else costs[:, None]
    r = (Wex * Rm).sum(0)
    turn = np.abs(np.diff(np.concatenate([np.zeros((W.shape[0], 1)), Wex], 1), axis=1))
    r -= (turn * cst).sum(0)
    if carry_k is not None: r += Wex[carry_k] * np.nan_to_num(diff) / 252
    return r, Wex
idx = lambda d: next(t for t in range(T) if dates[t] >= d)
t18, t22 = idx("2018-01-01"), idx("2022-01-01")
def st(r):
    v = np.cumprod(1+r); mdd = (v/np.maximum.accumulate(v)-1).min(); sd = r.std()
    return dict(cagr=v[-1]**(252/len(r))-1, sh=r.mean()/sd*math.sqrt(252) if sd else 0, mdd=mdd, vol=sd*math.sqrt(252))
res = {}
for n, (fam, W) in STRAT.items():
    r, Wex = run(W); r5, _ = run(W, costs=np.full(K, 0.0005))
    res[n] = dict(fam=fam, r=r, r5=r5, expo=np.abs(Wex[:, t18:]).sum(0).mean())
for n, W in CS.items():
    r, Wex = run(W, cs=True); res[n] = dict(fam="Ranking", r=r, r5=r, expo=np.abs(Wex[:, t18:]).sum(0).mean())
Wc = np.zeros((K, T)); Wc[iu] = np.where(np.isfinite(diff), np.sign(diff), 0)
r, Wex = run(Wc, carry_k=iu); res["Carry · EUR/USD según diferencial BCE−Fed (con el diferencial)"] = dict(fam="Carry", r=r, r5=r, expo=1.0)
# ---------- Sharpe deflactado ----------
N01 = NormalDist(); emc = 0.5772156649; names = list(res); N = len(names)
srs = np.array([res[n]["r"][t18:].mean()/res[n]["r"][t18:].std() for n in names])
sr0 = math.sqrt(srs.var(ddof=1))*((1-emc)*N01.inv_cdf(1-1/N)+emc*N01.inv_cdf(1-1/(N*math.e)))
def dsr(r):
    r = r[t18:]; n = len(r); sd = r.std(); sr = r.mean()/sd; sk = ((r-r.mean())**3).mean()/sd**3; ku = ((r-r.mean())**4).mean()/sd**4
    return N01.cdf((sr-sr0)*math.sqrt(n-1)/math.sqrt(1-sk*sr+(ku-1)/4*sr*sr))
print(f"Datos: {dates[0]} -> {dates[-1]}, {K} pares. Estrategias: {N}. Sharpe anual que daría la mejor SOLO por suerte: {sr0*math.sqrt(252):.2f}")
print("Rentabilidades sin apalancamiento (cada par 1/10 del capital). 'A 10 % vol.' = rentabilidad anual escalada a una volatilidad del 10 %.\n")
print(f"{'':66}{'Anual':>7}{'Vol.':>6}{'Sharpe':>7}{'CaídaMáx':>9}{'A10%vol':>8}{'Covid':>7}{'2022':>7}{'Sh18-21':>8}{'Sh22-26':>8}{'P.real':>7}{'Coste5pb':>9}")
for n in sorted(names, key=lambda n: -st(res[n]["r"][t18:])["sh"]):
    x = res[n]; a, i, o = st(x["r"][t18:]), st(x["r"][t18:t22]), st(x["r"][t22:])
    cv = np.prod(1+x["r"][idx("2020-02-19"):idx("2020-03-24")])-1; y = np.prod(1+x["r"][idx("2022-01-01"):idx("2022-12-31")])-1
    a10 = a["sh"]*0.10 if a["vol"] else 0
    print(f"{n[:66]:66}{a['cagr']:7.1%}{a['vol']:6.1%}{a['sh']:7.2f}{a['mdd']:9.1%}{a10:8.1%}{cv:7.1%}{y:7.1%}{i['sh']:8.2f}{o['sh']:8.2f}{dsr(x['r']):7.0%}{st(x['r5'][t18:])['sh']:9.2f}")
ins = sorted(names, key=lambda n: -st(res[n]["r"][t18:t22])["sh"]); oos = {n: i+1 for i, n in enumerate(sorted(names, key=lambda n: -st(res[n]["r"][t22:])["sh"]))}
print(f"\nLas 6 mejores en 2018-2021 y su puesto en 2022-2026 (de {N}):")
for i, n in enumerate(ins[:6]): print(f"  {i+1}. {n[:66]:66} -> {oos[n]}")
print("\nComportamiento de cada par (2018-2026): tendencia del precio y volatilidad")
for k, p in enumerate(pairs):
    s = st(R[k, t18:]); print(f"  {p}: variación total {C[k,-1]/C[k,t18]-1:+7.1%}  volatilidad {s['vol']:5.1%}  peor caída {s['mdd']:7.1%}")
