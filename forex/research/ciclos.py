"""Parte A: ¿hay ciclos reales en las divisas del G10? (análisis sobre una COPIA de la base; 2026-12-07).

Uso (desde la carpeta forex, sobre una copia; necesita numpy y scipy):
    python research/ciclos.py copia_fx_data.db
Resultado: sin ciclos en la dirección; ciclo diario muy claro en la volatilidad. Ver forex/CLAUDE.md.

Reglas fijadas antes de mirar:
- Series: rentabilidad (dirección) y |rentabilidad| (volatilidad), por par, en velas de 1 hora (tiempo de mercado:
  vela tras vela) y en velas diarias.
- Espectro (periodograma con FFT): el pico más alto cuenta como ciclo real solo si supera el percentil 99 del pico
  máximo en 200 barajados de la misma serie (corrige por buscar en todas las frecuencias a la vez).
- Estacionalidad: media por hora UTC (horario) y por día de la semana (diario); prueba de Kruskal-Wallis y
  estabilidad (correlación del perfil entre la primera y la segunda mitad).
- Retardos de Fibonacci (8, 13, 21, 34, 55, 89, 144 velas) frente a retardos de control (10, 15, 20, 30, 50, 100,
  150): autocorrelación; significativa si |z| > 3,2 (Bonferroni para 14 retardos × 9 pares × 2 frecuencias).
- Un efecto solo cuenta si tiene el mismo signo en las dos mitades.
"""

import sqlite3
import sys

import numpy as np
from scipy import stats

DB = sys.argv[1]
rng = np.random.default_rng(7)
FIB = [8, 13, 21, 34, 55, 89, 144]
CONTROL = [10, 15, 20, 30, 50, 100, 150]
Z_CRIT = 3.2
SHUFFLES = 200

c = sqlite3.connect(DB)
pairs = [r[0] for r in c.execute("SELECT pair FROM fx_pairs ORDER BY pair")]


def load(pair, table, tcol):
    rows = c.execute(
        f"SELECT x.{tcol}, x.close FROM {table} x JOIN fx_pairs p ON p.id = x.pair_id "
        f"WHERE p.pair = ? AND x.close > 0 ORDER BY x.{tcol}",
        (pair,),
    ).fetchall()
    t = [r[0] for r in rows]
    px = np.array([r[1] for r in rows])
    return t[1:], np.diff(np.log(px))


def periodogram(x):
    x = x - x.mean()
    p = np.abs(np.fft.rfft(x)) ** 2 / len(x)
    return p[1:]  # sin la frecuencia 0


def peak_test(x, min_period=2):
    n = len(x)
    p = periodogram(x)
    freqs = np.arange(1, len(p) + 1) / n
    band = 1 / freqs >= min_period
    real_max = p[band].max()
    real_period = 1 / freqs[band][np.argmax(p[band])]
    maxes = np.array([periodogram(rng.permutation(x))[band].max() for _ in range(SHUFFLES)])
    p_value = (np.sum(maxes >= real_max) + 1) / (SHUFFLES + 1)
    top = np.argsort(p[band])[::-1][:3]
    tops = [(1 / freqs[band][i], p[band][i] / np.percentile(maxes, 99)) for i in top]
    return real_period, real_max / np.percentile(maxes, 99), p_value, tops


def acf(x, lag):
    x = x - x.mean()
    return float(np.dot(x[:-lag], x[lag:]) / np.dot(x, x))


def lag_tests(x):
    out = {}
    half = len(x) // 2
    for lag in FIB + CONTROL:
        r, r1, r2 = acf(x, lag), acf(x[:half], lag), acf(x[half:], lag)
        z = r * np.sqrt(len(x))
        out[lag] = (r, z, r1, r2)
    return out


def seasonality(times, x, key):
    groups = {}
    for t, v in zip(times, x):
        groups.setdefault(key(t), []).append(v)
    keys = sorted(groups)
    kw = stats.kruskal(*[groups[k] for k in keys]).pvalue
    half = len(x) // 2
    a, b = {}, {}
    for i, (t, v) in enumerate(zip(times, x)):
        (a if i < half else b).setdefault(key(t), []).append(v)
    pa = np.array([np.mean(a[k]) for k in keys if k in a and k in b])
    pb = np.array([np.mean(b[k]) for k in keys if k in a and k in b])
    stab = float(np.corrcoef(pa, pb)[0, 1])
    means = {k: float(np.mean(groups[k])) for k in keys}
    return kw, stab, means


def report(freq, table, tcol, key, keyname, unit):
    print(f"\n################ {freq.upper()} ################")
    fib_hits, ctl_hits, fib_stable, ctl_stable = 0, 0, 0, 0
    dir_rows, vol_rows = [], []
    for pair in pairs:
        t, r = load(pair, table, tcol)
        per, ratio, pv, tops = peak_test(r)
        vper, vratio, vpv, vtops = peak_test(np.abs(r))
        kw, stab, means = seasonality(t, r, key)
        vkw, vstab, vmeans = seasonality(t, np.abs(r), key)
        lags = lag_tests(r)
        for lag, (rr, z, r1, r2) in lags.items():
            sig = abs(z) > Z_CRIT
            same = np.sign(r1) == np.sign(r2) and r1 != 0
            if lag in FIB:
                fib_hits += sig
                fib_stable += sig and same
            else:
                ctl_hits += sig
                ctl_stable += sig and same
        best_up = max(means, key=means.get)
        best_dn = min(means, key=means.get)
        dir_rows.append((pair, len(r), per, ratio, pv, kw, stab, best_up, means[best_up], best_dn, means[best_dn]))
        vol_rows.append((pair, vtops, vpv, vkw, vstab, max(vmeans, key=vmeans.get), min(vmeans, key=vmeans.get)))
        sig_lags = [(lag, round(z, 1), round(r1, 4), round(r2, 4)) for lag, (rr, z, r1, r2) in lags.items()
                    if abs(z) > Z_CRIT]
        if sig_lags:
            print(f"  {pair}: retardos significativos (retardo, z, acf 1.ª mitad, acf 2.ª mitad): {sig_lags}")
    print(f"\nDIRECCIÓN (¿sube o baja con un ritmo?): pico del espectro / percentil 99 del azar (>1 = ciclo real)")
    print(f"{'par':7}{'n':>8}{'periodo pico':>14}{'pico/azar':>11}{'p':>7}{'KW ' + keyname:>12}{'estab.':>8}"
          f"   mejor {keyname} (media pb)   peor")
    for pair, n, per, ratio, pv, kw, stab, bu, mu, bd, md in dir_rows:
        print(f"{pair:7}{n:>8}{per:>11.1f} {unit}{ratio:>11.2f}{pv:>7.2f}{kw:>12.3f}{stab:>8.2f}"
              f"   {bu!s:>6} {mu * 1e4:+.2f}        {bd!s:>6} {md * 1e4:+.2f}")
    print("\nVOLATILIDAD (¿se mueve más a ciertos ritmos?): 3 periodos con más potencia (pico/azar)")
    for pair, vtops, vpv, vkw, vstab, hi, lo in vol_rows:
        tops = ", ".join(f"{p:.1f} {unit} ({x:.1f}×)" for p, x in vtops)
        print(f"  {pair:7} {tops} · p {vpv:.3f} · KW {vkw:.1e} · estabilidad {vstab:.2f} · más movida {hi}, menos {lo}")
    print(f"\nRETARDOS: significativos Fibonacci {fib_hits}/63 (estables {fib_stable}) · control {ctl_hits}/63 "
          f"(estables {ctl_stable})")


report("velas de 1 hora (2021-12 a 2026-12)", "fx_hourly", "ts", lambda t: int(t[11:13]), "hora", "h")
report(
    "velas diarias (2016-12 a 2026-12)",
    "fx_daily",
    "date",
    lambda t: __import__("datetime").date.fromisoformat(t[:10]).weekday(),
    "día",
    "d",
)
