import math

from forex_data.market import load_market
from forex_data.strategies import catalog, lab


def test_every_strategy_runs_and_respects_limits(filled):
    m = load_market(filled)
    for s in catalog.CATALOG:
        w, r, g = catalog.run(s, m)
        assert len(r) == len(m.dates)
        assert all(math.isfinite(x) for x in r)
        assert max(g) <= (3.0 + 1e-9 if "volatilidad" in s.name else 1.0 + 1e-9), s.name


def test_no_lookahead_changing_future_prices(filled):
    """Los pesos de un día no cambian si se alteran precios posteriores."""
    m = load_market(filled)
    cut = 1200
    w_before = {s.name: catalog.run(s, m)[0] for s in catalog.CATALOG[:12]}
    for p in m.pairs:
        m.close[p] = m.close[p][:cut] + [x * 1.5 for x in m.close[p][cut:]]
    for c in m.currencies:
        m.value[c] = m.value[c][:cut] + [x * 1.3 for x in m.value[c][cut:]]
    for s in catalog.CATALOG[:12]:
        w_after = catalog.run(s, m)[0]
        for k in w_after:
            assert w_after[k][: cut - 1] == w_before[s.name][k][: cut - 1], s.name


def test_carry_ranks_by_interest_rate(filled):
    m = load_market(filled)
    w = catalog._ranking(catalog.score_carry)(m)
    t = len(m.dates) - 1
    assert w["USD"][t] > 0 and w["JPY"][t] < 0  # USD tiene el tipo más alto y JPY el más bajo


def test_lab_rows(filled):
    m = load_market(filled)
    rows = lab.evaluate(m, start=m.dates[300], split=m.dates[1000])
    assert len(rows) == len(catalog.CATALOG)
    assert all(r.prob_real is None or 0 <= r.prob_real <= 1 for r in rows)
    assert lab.luck_threshold(rows) is not None
