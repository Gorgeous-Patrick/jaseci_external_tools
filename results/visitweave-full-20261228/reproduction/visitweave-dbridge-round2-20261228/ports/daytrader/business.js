'use strict';
const {QueryTypes}=require('sequelize');
const { Holding, QuoteForHolding } = require('./models');

// Same read-only integer-cent subset as PortfolioRead. No quote memoization.

// Correlated read followed by reconstruction at the original consumer.
async function joinedRead(actor, origin, transaction) {
  const rows = await Holding.sequelize.query(`
    SELECT p.edge_id AS occurrence, p.id AS p_id, p.account_id AS p_account_id, p.holding_id AS p_holding_id, p.quantity AS p_quantity, p.purchase_price_cents AS p_purchase_price_cents, p.purchase_date AS p_purchase_date, p.quote_symbol AS p_quote_symbol,
           m.edge_id AS m_edge_id, m.holding_id AS m_holding_id, m.owner_id AS m_owner_id, m.quote_id AS m_quote_id, m.symbol AS m_symbol, m.company_name AS m_company_name, m.price_cents AS m_price_cents, m.open_cents AS m_open_cents, m.low_cents AS m_low_cents, m.high_cents AS m_high_cents, m.change_cents AS m_change_cents, m.volume AS m_volume
    FROM vw_holding p
    LEFT JOIN LATERAL (
      SELECT t.* FROM vw_quote_for_holding t WHERE t.holding_id=p.id AND t.owner_id=:actor
    ) m ON TRUE
    WHERE p.account_id=:actor`.trim().split(/\s+/).join(" "), {
      replacements: {actor, origin}, transaction, type: QueryTypes.SELECT
    });
  const positions = new Map(), outer = [], inner = [];
  for (const r of rows) {
    if (!positions.has(r.occurrence)) {
      positions.set(r.occurrence,outer.length);
      outer.push({id: r.p_id, account_id: r.p_account_id, holding_id: r.p_holding_id, quantity: r.p_quantity, purchase_price_cents: r.p_purchase_price_cents, purchase_date: r.p_purchase_date, quote_symbol: r.p_quote_symbol});
      inner.push([]);
    }
    if (r.m_edge_id !== null)
      inner[positions.get(r.occurrence)].push({edge_id: r.m_edge_id, holding_id: r.m_holding_id, owner_id: r.m_owner_id, quote_id: r.m_quote_id, symbol: r.m_symbol, company_name: r.m_company_name, price_cents: r.m_price_cents, open_cents: r.m_open_cents, low_cents: r.m_low_cents, high_cents: r.m_high_cents, change_cents: r.m_change_cents, volume: r.m_volume});
  }
  return [outer, inner];
}

async function portfolio(actor, input, transaction) {
  const [holdings, perRow] = await joinedRead(actor, actor, transaction);
  const rows = [];
  let total_basis_cents = 0;
  let total_value_cents = 0;
  for (let i = 0; i < holdings.length; i++) {
    const quotes = perRow[i];
    if (quotes.length !== 1) throw new Error('Holding must reference one quote');
    const holding = holdings[i];
    const quote = quotes[0];
    if (quote.symbol !== holding.quote_symbol) throw new Error('Quote foreign key mismatch');
    rows.push({holding_id: holding.holding_id, quantity: holding.quantity,
      purchase_price_cents: holding.purchase_price_cents, purchase_date: holding.purchase_date,
      symbol: quote.symbol, company_name: quote.company_name, price_cents: quote.price_cents,
      open_cents: quote.open_cents, low_cents: quote.low_cents, high_cents: quote.high_cents,
      change_cents: quote.change_cents, volume: quote.volume});
    total_basis_cents += holding.quantity * holding.purchase_price_cents;
    total_value_cents += holding.quantity * quote.price_cents;
  }
  return {rows, total_basis_cents, total_value_cents,
    total_gain_cents: total_value_cents - total_basis_cents};
}
module.exports = {portfolio};
