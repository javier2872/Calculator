import math
import random

from forex_data.market import load_market
from forex_data.strategies import catalog, statarb


def random_walk(n, seed, sd=0.005):
    rnd, x, out = random.Random(seed), 0.0, []
    for _ in range(n):
        x += rnd.gauss(0, sd)
        out.append(x)
    return out


def test_ols_recovers_line():
    x = [0.1 * i for i in range(50)]
    a, b = statarb._ols(x, [1.0 + 2.0 * v for v in x])
    assert math.isclose(a, 1.0, abs_tol=1e-9) and math.isclose(b, 2.0, abs_tol=1e-9)


def test_adf_separates_stationary_from_random_walk():
    rnd = random.Random(1)
    noise = [rnd.gauss(0, 1) for _ in range(252)]
    assert statarb.adf_t(noise) < statarb.EG_CRITICAL
    assert statarb.adf_t(random_walk(252, 2)) > statarb.EG_CRITICAL


def cointegrated(n=900, shock_at=600, shock=0.03):
    """B es un paseo aleatorio; A = B + ruido estacionario, con un salto temporal del spread en `shock_at`."""
    lb = random_walk(n, 3)
    rnd = random.Random(4)
    la = [v + rnd.gauss(0, 0.002) + (shock if shock_at <= t < shock_at + 5 else 0.0) for t, v in enumerate(lb)]
    return [math.exp(v) for v in la], [math.exp(v) for v in lb]


def test_pairs_enter_against_divergence_and_exit():
    va, vb = cointegrated()
    wa, wb = statarb.pair_positions(va, vb)
    assert all(x == 0 for x in wa[: statarb.PAIR_WINDOW - 1])  # sin ventana completa no opera
    assert wa[600] < 0 < wb[600]  # A se dispara: vender A, comprar B
    assert wa[640] == 0 and wb[640] == 0  # el spread volvió: posición cerrada
    assert all(abs(a) + abs(b) <= 1 + 1e-9 for a, b in zip(wa, wb))


def test_pairs_no_lookahead():
    va, vb = cointegrated()
    before = statarb.pair_positions(va, vb)
    cut = 700
    va2 = va[:cut] + [x * 1.2 for x in va[cut:]]
    after = statarb.pair_positions(va2, vb)
    assert after[0][:cut] == before[0][:cut] and after[1][:cut] == before[1][:cut]


def garch_series(n, w, a, b, seed=5):
    rnd, s2, out = random.Random(seed), w / (1 - a - b), []
    for _ in range(n):
        x = rnd.gauss(0, math.sqrt(s2))
        out.append(x)
        s2 = w + a * x * x + b * s2
    return out


def test_garch_fit_recovers_parameters():
    r = garch_series(3000, 2e-6, 0.08, 0.90)
    _, a, b = statarb.fit_garch(r)
    assert abs(a - 0.08) <= 0.04 and abs(b - 0.90) <= 0.05


def test_garch_scale_bounded_and_no_lookahead():
    r = garch_series(1200, 2e-6, 0.08, 0.90)
    dates = [f"{2015 + t // 250}-01-{1 + t % 28:02d}" for t in range(len(r))]
    sc = statarb.garch_scale(r, dates, 0.10, 3.0)
    assert all(0 < s <= 3.0 for s in sc)
    assert all(s == 1.0 for s in sc[: statarb.GARCH_MIN_OBS])
    cut = 900
    sc2 = statarb.garch_scale(r[:cut] + [x * 5 for x in r[cut:]], dates, 0.10, 3.0)
    assert sc2[:cut] == sc[:cut]


def test_catalog_v3_strategies_run(filled):
    m = load_market(filled)
    names = [s.name for s in catalog.CATALOG if s.family == "Libros"]
    assert len(names) == 4 and len(catalog.CATALOG) == 43
    for s in catalog.CATALOG:
        if s.family != "Libros":
            continue
        w, r, g = catalog.run(s, m)
        assert len(r) == len(m.dates) and all(math.isfinite(x) for x in r)
        assert max(g) <= (3.0 + 1e-9 if "volatilidad" in s.name else 1.0 + 1e-9), s.name
