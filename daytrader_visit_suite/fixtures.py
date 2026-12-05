"""Deterministic scaling probes; no claim to reproduce the Java load generator."""
SCALES = {"holdings10": 10, "holdings100": 100, "empty": 0}


def make_fixture(scale="holdings10", seed=42):
    count = SCALES[scale]
    # Shared quotes are intentional: two holdings can reference the same stock.
    # Distinct-symbol count controls cache reuse independently of row count.
    unique = max(1, count // 2)
    nodes, edges = [], []
    for i in range(unique + 3):
        price = 1000 + ((i * 137 + seed) % 9000)
        nodes.append(dict(id=f"quote:{i}", type="Quote", fields=dict(
            symbol=f"s:{i}", company_name=f"Company {i}", price_cents=price,
            open_cents=price - 20, low_cents=price - 50, high_cents=price + 80,
            change_cents=20, volume=10000 + i)))
    for i in range(count + 3):
        target = (i * 7 + seed) % unique
        key = f"holding:{i}"
        nodes.append(dict(id=key, type="Holding", fields=dict(holding_id=i,
            quantity=1 + i % 7, purchase_price_cents=900 + i * 17,
            purchase_date="2026-01-01T00:00:00Z", quote_symbol=f"s:{target}")))
        edges.append(dict(source=key, type="QuotedBy", target=f"quote:{target}"))
        if i < count:
            edges.append(dict(source="@actor", type="OwnsHolding", target=key))
    return dict(nodes=nodes, edges=edges, metadata=dict(
        app="daytrader", operation="PortfolioRead", scale=scale, seed=seed,
        selected_holdings=count, selected_distinct_symbols=len({
            n['fields']['quote_symbol'] for n in nodes
            if n['type'] == 'Holding' and n['fields']['holding_id'] < count}),
        logical_read_calls=1 + count, default_generator=False,
        money="exact integer cents; integral quantities only",
        account_binding="authenticated Root represents the selected account",
        unselected_holdings=3, scope="read path only; not full servlet/JSP transaction"))


def operations():
    return [dict(op_id="portfolio", walker="PortfolioRead", payload={})]
