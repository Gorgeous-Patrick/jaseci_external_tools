"""Independent relational SELECT oracle. Shared symbols retain one output per holding."""
import sqlite3


def reference(fixture):
    with sqlite3.connect(":memory:") as db:
        db.execute("CREATE TABLE holdings (id INTEGER PRIMARY KEY, quantity INTEGER, purchase INTEGER, purchased TEXT, symbol TEXT, selected INTEGER)")
        db.execute("CREATE TABLE quotes (symbol TEXT PRIMARY KEY, company TEXT, price INTEGER, opened INTEGER, low INTEGER, high INTEGER, change INTEGER, volume INTEGER)")
        selected = {e['target'] for e in fixture['edges'] if e['source'] == '@actor' and e['type'] == 'OwnsHolding'}
        for node in fixture['nodes']:
            f = node['fields']
            if node['type'] == 'Holding':
                db.execute("INSERT INTO holdings VALUES (?,?,?,?,?,?)", (
                    f['holding_id'], f['quantity'], f['purchase_price_cents'],
                    f['purchase_date'], f['quote_symbol'], node['id'] in selected))
            else:
                db.execute("INSERT INTO quotes VALUES (?,?,?,?,?,?,?,?)", (
                    f['symbol'], f['company_name'], f['price_cents'], f['open_cents'],
                    f['low_cents'], f['high_cents'], f['change_cents'], f['volume']))
        names = ['holding_id','quantity','purchase_price_cents','purchase_date',
                 'symbol','company_name','price_cents','open_cents','low_cents',
                 'high_cents','change_cents','volume']
        rows = [dict(zip(names, row)) for row in db.execute(
            "SELECT h.id,h.quantity,h.purchase,h.purchased,q.* FROM holdings h JOIN quotes q ON q.symbol=h.symbol WHERE h.selected=1 ORDER BY h.id")]
    basis = sum(r['quantity'] * r['purchase_price_cents'] for r in rows)
    value = sum(r['quantity'] * r['price_cents'] for r in rows)
    return dict(rows=rows, total_basis_cents=basis, total_value_cents=value,
                total_gain_cents=value-basis)


def validate_fixture(fixture):
    by_id = {n['id']: n for n in fixture['nodes']}
    assert len(by_id) == len(fixture['nodes'])
    for n in fixture['nodes']:
        if n['type'] != 'Holding':
            continue
        targets = [e['target'] for e in fixture['edges'] if e['source'] == n['id'] and e['type'] == 'QuotedBy']
        assert len(targets) == 1
        q = by_id[targets[0]]
        assert q['type'] == 'Quote' and q['fields']['symbol'] == n['fields']['quote_symbol']
    result = reference(fixture)
    assert len(result['rows']) == fixture['metadata']['selected_holdings']
    return dict(passed=True, nodes=len(by_id), edges=len(fixture['edges']))
