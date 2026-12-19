"""DayTrader doPortfolio read path, adapted from pinned Java sources.

The authenticated Root represents the selected account. OwnsHolding is the
account foreign key; QuotedBy is holding.quote_symbol. No repeated quote is
eliminated by business code. Prices are exact integer cents and quantities
are integral in this declared fixture subset. No servlet notifications/writes.
"""
node Holding {
    has holding_id: int, quantity: int, purchase_price_cents: int,
        purchase_date: str, quote_symbol: str;
}
node Quote {
    has symbol: str, company_name: str, price_cents: int,
        open_cents: int, low_cents: int, high_cents: int,
        change_cents: int, volume: int;
}
edge OwnsHolding {}
edge QuotedBy {}

walker PortfolioRead {
    has rows: list[dict] = [], total_basis_cents: int = 0,
        total_value_cents: int = 0;
    can get_holdings with Root entry {
        visit [->:OwnsHolding:->[?:Holding]];
    }
    can get_quote with Holding entry {
        quotes = [->:QuotedBy:->[?:Quote]];
        if len(quotes) != 1 { raise ValueError("Holding must reference one quote"); }
        quote = quotes[0];
        if quote.symbol != here.quote_symbol { raise ValueError("Quote foreign key mismatch"); }
        self.rows.append({"holding_id": here.holding_id, "quantity": here.quantity,
            "purchase_price_cents": here.purchase_price_cents,
            "purchase_date": here.purchase_date, "symbol": quote.symbol,
            "company_name": quote.company_name, "price_cents": quote.price_cents,
            "open_cents": quote.open_cents, "low_cents": quote.low_cents,
            "high_cents": quote.high_cents, "change_cents": quote.change_cents,
            "volume": quote.volume});
        self.total_basis_cents += here.quantity * here.purchase_price_cents;
        self.total_value_cents += here.quantity * quote.price_cents;
    }
    can finish with Root exit {
        report {"rows": self.rows, "total_basis_cents": self.total_basis_cents,
            "total_value_cents": self.total_value_cents,
            "total_gain_cents": self.total_value_cents - self.total_basis_cents};
    }
}

import from native_suite { import_graph, inspect_graph }
walker SuiteRoot { can identify with Root entry { report jid(here); } }
walker SuiteImport {
    has roots: dict;
    can load with Root entry {
        if [-->] { raise ValueError("Fixture root is not empty"); }
        report import_graph({"Holding": Holding, "Quote": Quote},
            {"OwnsHolding": OwnsHolding, "QuotedBy": QuotedBy}, self.roots);
    }
}
walker SuiteInspect {
    has mapping: dict;
    can inspect with Root entry { report inspect_graph(self.mapping); }
}
