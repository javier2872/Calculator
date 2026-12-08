"""Comandos de la estrategia M (momentum 6-1) para paper trading."""

from __future__ import annotations

from .. import config


def register(sub) -> dict:
    sub.add_parser("momentum-now", help="cartera de la estrategia M en la última decisión de fin de mes")
    p = sub.add_parser("momentum-orders", help="acciones a comprar/vender para tener la cartera de la estrategia M")
    p.add_argument("--capital", type=float, required=True, help="valor total de la cuenta en USD (acciones + liquidez)")
    p.add_argument("--holdings", help="CSV con lo que ya tienes: columnas ticker,shares (sin él, cartera vacía)")
    p.add_argument("--fractions", action="store_true", help="fracciones de acción (4 decimales) en vez de enteras")
    return {"momentum-now": momentum_now, "momentum-orders": momentum_orders}


def _load(conn):
    from ..strategies import momentum

    m = momentum.load_market(conn)
    if not m.dates:
        print("No hay precios. Ejecuta antes prices-backfill.")
        return None, None
    dec = momentum.current(m, config.STRATEGY_M["params"])
    if dec is None:
        print("Todavía no hay ninguna decisión de fin de mes en los datos.")
        return m, None
    return m, dec


def _header(conn, m, dec) -> None:
    from ..strategies import momentum

    cfg = config.STRATEGY_M
    print(f"Estrategia {cfg['name']} v{cfg['version']} (reglas fijadas el {cfg['fixed']})")
    print(f"Última decisión: {dec.date}. Datos hasta {m.dates[-1]}.")
    if dec.date[:7] != m.dates[-1][:7]:
        print("La siguiente decisión es el último día de este mes: actualiza los precios ese día, tras el cierre.")
    change = momentum.membership_last_change(conn)
    if change:
        print(f"Composición del índice: último cambio registrado {change} (actualízala con load-universe).")


def momentum_now(conn, args):
    m, dec = _load(conn)
    if dec is None:
        return 1
    _header(conn, m, dec)
    if not dec.picks:
        print("Sin cartera: hay menos valores con puntuación que los que pide la estrategia.")
        return 0
    print(f"\n{'Valor':6} {'Subida 6-1':>11} {'Peso hoy':>9}")
    for tk, s in dec.picks:
        w = dec.weights.get(tk, 0.0)
        note = "" if w else "  salió del índice: vender (liquidez hasta la próxima decisión)"
        print(f"{tk:6} {s:11.1%} {w:9.1%}{note}")
    return 0


def momentum_orders(conn, args):
    from ..strategies import orders

    m, dec = _load(conn)
    if dec is None:
        return 1
    try:
        holdings = orders.read_holdings(args.holdings) if args.holdings else {}
        prices, price_dates = orders.last_prices(conn)
        lines = orders.plan_orders(dec.weights, prices, args.capital, holdings, args.fractions)
    except (OSError, ValueError) as e:
        print(f"Error: {e}")
        return 1
    _header(conn, m, dec)
    print(
        f"Órdenes para un capital de {args.capital:,.2f} USD, "
        f"{'con fracciones de acción' if args.fractions else 'en acciones enteras'}."
    )
    print(f"Cartera actual: {'leída de ' + args.holdings if args.holdings else 'vacía (no se indicó --holdings)'}\n")
    print(f"{'Valor':6} {'Precio':>9} {'Peso':>6} {'Objetivo':>11} {'Tienes':>11}  {'Orden':20} {'Importe':>10}")
    invested = 0.0
    for x in lines:
        order = "-" if x.delta == 0 else f"{'COMPRAR' if x.delta > 0 else 'VENDER'} {abs(x.delta):g}"
        price = f"{x.price:9.2f}" if x.price else f"{'sin dato':>9}"
        print(f"{x.ticker:6} {price} {x.weight:6.1%} {x.target:11g} {x.current:11g}  {order:20} {x.amount:10,.2f}")
        invested += x.target * (x.price or 0.0)
    buys = sum(x.amount for x in lines if x.delta > 0)
    sells = sum(x.amount for x in lines if x.delta < 0)
    print(
        f"\nCompras {buys:,.2f} USD · ventas {sells:,.2f} USD · invertido tras las órdenes {invested:,.2f} USD "
        f"({invested / args.capital:.1%}) · liquidez {args.capital - invested:,.2f} USD"
    )
    zero = [x.ticker for x in lines if x.weight > 0 and x.target == 0]
    if zero:
        print(f"Aviso: no cabe ni una acción de {', '.join(zero)} con este capital: usa --fractions.")
    old = sorted({d for t, d in price_dates.items() if t in {x.ticker for x in lines} and d < m.dates[-1]})
    if old:
        print(f"Aviso: algún precio es anterior a {m.dates[-1]} ({', '.join(old)}): revisa los datos de ese valor.")
    small = [x.ticker for x in lines if 0 < x.amount < config.ORDERS_MIN_AMOUNT]
    if small:
        print(
            f"Aviso: órdenes de menos de {config.ORDERS_MIN_AMOUNT:.0f} USD ({', '.join(small)}): "
            "la comisión mínima de IB (1 USD) pesa más."
        )
    print("Las órdenes se introducen a mano en TWS al cierre de la sesión siguiente a la decisión de fin de mes;")
    print("este comando no se conecta a IB.")
    return 0
