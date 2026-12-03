"""Estrategias de los libros (Kaufman, Elder, Liu/QTS, Hilpisch) sobre el Ibex, junto con las 25 ya probadas."""
import sys, io, contextlib, runpy, math
import numpy as np
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    G = runpy.run_path(sys.argv[0].replace("libros.py", "laboratorio.py"), run_name="lab")
g = lambda n: G[n]
C,H,L,V,R,K,T,dates,tick,first,alive,nalive = [g(x) for x in "C H L V R K T dates tick first alive nalive".split()]
ema,stateful,sleeves,ranked,portfolio,stats,month_end,week_end = [g(x) for x in "ema stateful sleeves ranked portfolio stats month_end week_end".split()]
roll_mean,roll_std,valid_after,gt,lt,nz,IDX,IDX200,mom121,S0,res0 = [g(x) for x in "roll_mean roll_std valid_after gt lt nz IDX IDX200 mom121 S res".split()]
HIST,SMA200,ATR_ = g("HIST"), g("SMA200"), None
COST = 0.001
S = {}
# ---- Kaufman: KAMA (ER 10, rápida 2, lenta 30) y versión lenta (ER 40)
def kama(n, fast=2, slow=30):
    out = np.full((K, T), np.nan); fs, ss = 2/(fast+1), 2/(slow+1)
    for k in range(K):
        f = first[k]
        if f + n >= T: continue
        out[k, f+n] = C[k, f+n]
        for t in range(f+n+1, T):
            ch = abs(C[k,t]-C[k,t-n]); vol = np.abs(np.diff(C[k,t-n:t+1])).sum()
            er = ch/vol if vol else 0; sc = (er*(fs-ss)+ss)**2
            out[k,t] = out[k,t-1] + sc*(C[k,t]-out[k,t-1])
    return out
for n in (10, 40):
    KA = kama(n); up = KA > np.roll(KA, 1, 1) * 1.001; dn = KA < np.roll(KA, 1, 1) * 0.999
    S[f"Kaufman · KAMA {n} (sube=compra, baja=vende)"] = sleeves(stateful(np.nan_to_num(up), np.nan_to_num(dn)))
# ---- Kaufman: efecto fin de mes (último día del mes -> 4.º día del mes siguiente), Ibex completo
tom = np.zeros(T); cnt = 99
for t in range(T):
    if month_end[t]: cnt = 0; tom[t] = 1
    elif cnt < 3: cnt += 1; tom[t] = 1   # sigue invertido hasta el cierre del 4.º día (se decide al cierre)
    else: tom[t] = 0
S["Kaufman · Efecto fin de mes (Ibex, ~5 días/mes)"] = sleeves(np.tile(tom, (K, 1)))
# ---- Kaufman/Hirsch: noviembre-abril
mon = np.array([int(d[5:7]) for d in dates]); hir = np.isin(mon, [11,12,1,2,3,4]).astype(float)
# decidir el último día de octubre/abril: la señal al cierre de t refleja el mes del día siguiente
hir_dec = np.roll(hir, -1); hir_dec[-1] = hir[-1]
S["Kaufman · Hirsch: Ibex solo de noviembre a abril"] = sleeves(np.tile(hir_dec, (K, 1)))
mom_base = S0["Ranking · Momentum 12-1 (10 mejores)"][1]
S["Combinación · Momentum solo de noviembre a abril"] = mom_base * hir_dec
# ---- Kaufman: pico de volumen (contrario), máx. 5 días, objetivo 3 ATR
VOL60 = valid_after(roll_mean(V, 60), 60)
TR = np.zeros((K, T)); TR[:, 1:] = np.maximum(H[:,1:]-L[:,1:], np.maximum(abs(H[:,1:]-C[:,:-1]), abs(L[:,1:]-C[:,:-1])))
ATR20 = valid_after(roll_mean(TR, 20), 21)
Sv = np.zeros((K, T))
for k in range(K):
    left = 0; entry = None
    for t in range(first[k]+61, T):
        sig = V[k,t] >= 2*np.nan_to_num(VOL60[k,t-1], nan=np.inf) and C[k,t] < C[k,t-5]
        if sig: left = 5; entry = entry or (C[k,t], ATR20[k,t])
        elif left: left -= 1
        if entry and C[k,t] >= entry[0] + 3*entry[1]: left = 0
        if not left: entry = None
        Sv[k,t] = 1.0 if left else 0.0
S["Kaufman · Pico de volumen ≥2x tras 5 días de caída"] = sleeves(Sv)
# ---- Elder: Force Index 13 > 0 (tendencia) y Triple Screen (semanal MACD sube + Force Index 2 < 0 para entrar)
FI = np.zeros((K, T)); FI[:, 1:] = (C[:,1:]-C[:,:-1]) * V[:,1:]
FI13, FI2 = ema(FI, 13), ema(FI, 2)
S["Elder · Force Index 13 > 0"] = sleeves(np.nan_to_num(FI13 > 0).astype(float))
Wk = np.zeros((K, T)); cur = np.full(K, np.nan); prev = np.full(K, np.nan); wslope = np.zeros((K, T))
# MACD semanal: EMA12/26 sobre cierres semanales, histograma con señal 9; pendiente del histograma
wk_idx = [t for t in range(T) if week_end[t]]
CW = C[:, wk_idx]
def ema_vec(x, n):
    out = np.full_like(x, np.nan); a = 2/(n+1)
    for k in range(x.shape[0]):
        f = np.argmax(np.isfinite(x[k]));
        if f + n > x.shape[1]: continue
        out[k, f+n-1] = np.nanmean(x[k, f:f+n])
        for j in range(f+n, x.shape[1]): out[k, j] = out[k, j-1] + a*(x[k, j]-out[k, j-1])
    return out
for k in range(K): CW[k, :np.searchsorted(wk_idx, first[k])] = np.nan
MW = ema_vec(CW, 12) - ema_vec(CW, 26); SWg = ema_vec(MW, 9); HW = MW - SWg
slope_up = np.zeros_like(HW, bool); slope_up[:, 1:] = HW[:, 1:] > HW[:, :-1]
for j, t in enumerate(wk_idx):
    nxt = wk_idx[j+1] if j+1 < len(wk_idx) else T
    wslope[:, t:nxt] = slope_up[:, j][:, None]
S["Elder · Triple Screen (MACD semanal sube + Force Index 2 < 0)"] = sleeves(stateful((wslope > 0) & np.nan_to_num(FI2 < 0), wslope == 0))
# ---- Hilpisch: SMA 42/252 y reversión a la media 25
SMA42 = valid_after(roll_mean(C, 42), 42); SMA252 = valid_after(roll_mean(C, 252), 252); SMA25 = valid_after(roll_mean(C, 25), 25)
S["Hilpisch · Cruce de medias 42/252"] = sleeves(gt(SMA42, SMA252).astype(float))
S["Hilpisch · Reversión: 5 % bajo la media 25, sale al cruzarla"] = sleeves(stateful(lt(C, SMA25*0.95), gt(C, SMA25)))
# ---- Liu (QTS): momentum 6 meses largo-corto (7 mejores largos, 7 peores cortos)
m6 = np.roll(C, 21, 1)/np.roll(C, 126, 1) - 1
for k in range(K): m6[k, :first[k]+126] = np.nan
W = np.zeros((K, T)); cur = np.zeros(K)
for t in range(T):
    if month_end[t]:
        s = m6[:, t]; ok = np.isfinite(s) & alive[:, t]; cur = np.zeros(K)
        if ok.sum() >= 14:
            o = np.argsort(np.where(ok, s, np.nan)); o = [i for i in o if ok[i]]
            cur[o[-7:]] = 0.5/7; cur[o[:7]] = -0.5/7
    W[:, t] = cur
S["Liu (QTS) · Momentum 6 meses largo-corto"] = W
# ---- Liu (QTS): pairs trading por cointegración dentro de cada sector, z ±2 entra, |z|<1 sale
sectors = [["SAN","BBVA","CABK","SAB","BKT","UNI"], ["IBE","ELE","NTGY","ENG","RED","ANE"], ["ACS","FER","ANA","SCYR"],
           ["ACX","MTS"], ["COL","MRL"], ["GRF","ROVI"], ["IAG","AENA","AMS"], ["REP","NTGY"], ["ITX","PUIG"], ["MAP","CABK","SAN"]]
pairs = sorted({tuple(sorted((a, b))) for s in sectors for a in s for b in s if a < b})
LP = np.log(C)
Wp = np.zeros((K, T)); n_cointeg = []
years = sorted({d[:4] for d in dates if d >= "2018"})
for y in years:
    t0 = next(t for t in range(T) if dates[t][:4] == y); t1 = next((t for t in range(t0, T) if dates[t][:4] != y), T)
    active = []
    for a, b in pairs:
        i, j = tick.index(a), tick.index(b)
        if t0 - max(first[i], first[j]) < 252: continue
        x, yy = LP[j, t0-252:t0], LP[i, t0-252:t0]
        beta, alpha = np.polyfit(x, yy, 1); sp = yy - (alpha + beta*x)
        ds, lag = np.diff(sp), sp[:-1]; A = np.column_stack([np.ones_like(lag), lag]); coef, *_ = np.linalg.lstsq(A, ds, rcond=None)
        resid = ds - A @ coef; se = math.sqrt(resid @ resid/(len(ds)-2) / ((lag-lag.mean())**2).sum())
        if coef[1]/se < -3.34: active.append((i, j, alpha, beta, sp.mean(), sp.std()))
    n_cointeg.append((y, len(active)))
    if not active: continue
    cap = 1/max(len(active), 3)
    for i, j, al, be, mu, sd in active:
        pos = 0
        for t in range(t0, t1):
            z = (LP[i,t] - (al + be*LP[j,t]) - mu)/sd
            if pos == 0 and z < -2: pos = 1
            elif pos == 0 and z > 2: pos = -1
            elif pos != 0 and abs(z) < 1: pos = 0
            Wp[i, t] += pos*cap*0.5; Wp[j, t] -= pos*cap*0.5
S["Liu (QTS) · Pairs trading por cointegración (sectores)"] = Wp
# ---- Gestión del riesgo (Kaufman cap. 23-24): igual riesgo y control de volatilidad sobre el momentum
vol60 = np.full((K, T), np.nan)
for t in range(60, T): vol60[:, t] = R[:, t-59:t+1].std(1)
Wr = np.where(mom_base > 0, 1/np.where(vol60 > 0, vol60, np.nan), 0); Wr = np.nan_to_num(Wr)
Wr = Wr / np.where(Wr.sum(0) > 0, Wr.sum(0), 1)
# rebalanceo solo a fin de mes
cur = np.zeros(K); Wm = np.zeros((K, T))
for t in range(T):
    if month_end[t]: cur = Wr[:, t]
    Wm[:, t] = cur
S["Riesgo · Momentum ponderado por igual riesgo"] = Wm
def vol_target(Wbase, target=0.15, n=60):
    r, _ = portfolio(Wbase); scale = np.ones(T)
    for t in range(n, T):
        sd = r[t-n+1:t+1].std()*math.sqrt(252); scale[t] = min(1.0, target/sd) if sd > 0 else 1
    return Wbase * scale[None, :]
S["Riesgo · Momentum con control de volatilidad (15 %)"] = vol_target(mom_base)
idx_filter = S0["Filtro · Momentum solo si Ibex a partes iguales > media 200"][1]
S["Combinación · Momentum + filtro Ibex + control de volatilidad"] = vol_target(idx_filter)

# ---------- evaluación conjunta (25 anteriores + nuevas) ----------
idx_of = lambda d: next(t for t in range(T) if dates[t] >= d)
t18, t22 = idx_of("2018-01-01"), idx_of("2022-01-01")
res = {}
for n, W in S.items():
    r, ex = portfolio(W)
    res[n] = dict(r=r, ins=stats(r[t18:t22]), oos=stats(r[t22:]), all=stats(r[t18:]), expo=np.abs(ex[t18:]).mean(),
                  covid=np.prod(1+r[idx_of("2020-02-19"):idx_of("2020-03-17")])-1)
allres = {**{n: x for n, x in res0.items() if x["fam"] != "ref"}, **res}
names = list(allres); Ntr = len(names)
from statistics import NormalDist; N01 = NormalDist()
srs = np.array([allres[n]["r"][t18:].mean()/allres[n]["r"][t18:].std() for n in names])
emc = 0.5772156649
sr0 = math.sqrt(srs.var(ddof=1))*((1-emc)*N01.inv_cdf(1-1/Ntr) + emc*N01.inv_cdf(1-1/(Ntr*math.e)))
def dsr(r):
    r = r[t18:]; n = len(r); sd = r.std(); sr = r.mean()/sd; sk = ((r-r.mean())**3).mean()/sd**3; ku = ((r-r.mean())**4).mean()/sd**4
    return N01.cdf((sr-sr0)*math.sqrt(n-1)/math.sqrt(1-sk*sr+(ku-1)/4*sr*sr))
print(f"Pares cointegrados encontrados cada año: {n_cointeg}")
print(f"Estrategias probadas en total: {Ntr}. Sharpe anual que daría la mejor SOLO por suerte: {sr0*math.sqrt(252):.2f}\n")
print(f"{'':62}{'Anual':>7}{'Sharpe':>7}{'CaídaMáx':>9}{'Covid':>7}{'Invert.':>8}{'Sh18-21':>8}{'Sh22-26':>8}{'P.real':>8}")
bh = res0["Referencia · Comprar y mantener"]
print(f"{'Referencia · Comprar y mantener':62}{bh['all']['cagr']:7.1%}{bh['all']['sharpe']:7.2f}{bh['all']['mdd']:9.1%}{bh['covid']:7.1%}{1:8.0%}{bh['ins']['sharpe']:8.2f}{bh['oos']['sharpe']:8.2f}")
for n in sorted(res, key=lambda n: -res[n]["all"]["sharpe"]):
    x = res[n]; a = x["all"]
    print(f"{n:62}{a['cagr']:7.1%}{a['sharpe']:7.2f}{a['mdd']:9.1%}{x['covid']:7.1%}{x['expo']:8.0%}{x['ins']['sharpe']:8.2f}{x['oos']['sharpe']:8.2f}{dsr(x['r']):8.0%}")
print("\nPara comparar, las mejores de la tanda anterior con la nueva corrección:")
for n in ["Ranking · Momentum 12-1 (10 mejores)", "Filtro · Momentum solo si Ibex a partes iguales > media 200", "Filtro · Momentum solo si EUR/USD > media 200"]:
    x = res0[n]; a = x["all"]
    print(f"{n:62}{a['cagr']:7.1%}{a['sharpe']:7.2f}{a['mdd']:9.1%}{x['covid']:7.1%}{x['expo']:8.0%}{x['ins']['sharpe']:8.2f}{x['oos']['sharpe']:8.2f}{dsr(x['r']):8.0%}")
ins = sorted(names, key=lambda n: -allres[n]["ins"]["sharpe"]); oos = {n: i+1 for i, n in enumerate(sorted(names, key=lambda n: -allres[n]["oos"]["sharpe"]))}
print(f"\nLas 6 mejores en 2018-2021 de las {Ntr} y su puesto en 2022-2026:")
for i, n in enumerate(ins[:6]): print(f"  {i+1}. {n:62} -> {oos[n]}")
