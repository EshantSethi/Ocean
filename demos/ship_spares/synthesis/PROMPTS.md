# Synthesis prompts — Demo B (ship-spares procurement assistant)

The documents in `docs/` are synthetic. They were written by an LLM (Claude Opus 5.5, in the
development session) from the prompts below. The CSV was written directly, and the Markdown sources
in this folder were rendered to PDF with `python scripts/render_demo_docs.py`. Companies, part
numbers and prices are fictional. Engine model names are used only as realistic labels.

Gaps and contradictions were planted **on purpose**. The factory is never told about them.

## Shared context

> You are writing procurement documents for the technical department of "Harbourline Shipping
> Services", a fictional ship manager with a fleet of bulk carriers and tankers. Use realistic
> marine-engineering vocabulary, concrete numbers and plain ASCII characters (no umlauts or
> currency symbols; write "USD"). Length for PDFs: 400–700 words.

## Prompt 1 — `spares_catalogue.csv`

> Produce a CSV catalogue of 45 engine-room spare parts with the columns
> `part_no, description, category, compatible_engine, supplier, unit_price_usd, stock_qty,
> warehouse, lead_time_days, min_order_qty`. Use three suppliers: Oceanic Marine Spares
> (Singapore), Nordic Engine Parts (Rotterdam) and Konkan Marine Supply (Mumbai). Use the engine
> families MAN B&W 6S50MC-C, Wartsila 6L32, Yanmar 6EY18 and Caterpillar 3516. Categories: fuel
> injection, cylinder unit, turbocharger, pumps, filters, gaskets & seals, bearings, valves,
> electrical. Some items must be out of stock (stock_qty 0). Give some Nordic Engine Parts
> items a lead time of 21 days.

## Prompt 2 — `supplier_terms_oceanic_marine.md`

> Write the supply terms of Oceanic Marine Spares Pte. Ltd. (Singapore): scope, ordering,
> minimum order value, payment terms, delivery (ports served, standard and expedited
> lead times with surcharge), packing and documentation, warranty period and exclusions,
> returns, and contact details.

## Prompt 3 — `supplier_terms_nordic_engine.md`

> Write the supply terms of Nordic Engine Parts B.V. (Rotterdam): OEM certification,
> payment terms, a sentence stating that **the standard lead time for all catalogue items is
> 10 days** (this deliberately contradicts the 21-day lead times in the CSV), delivery to
> ports, dangerous-goods restrictions, warranty, and claims procedure.

## Prompt 4 — `procurement_procedure.md`

> Write Harbourline's internal "Spare Parts Procurement Procedure" (TECH-PRO-07): requisition
> steps, approval thresholds by order value, number of quotations required, critical-spares
> classification and minimum stock on board, emergency procurement, preferred-supplier rule,
> and record keeping. Do not include any currency exchange rates or market prices.

## Planted for evaluation (not given to the factory)

| What | Where |
|---|---|
| Contradiction: Nordic lead time 10 days (terms) vs 21 days (some CSV rows) | supplier_terms_nordic_engine vs spares_catalogue.csv |
| Unsupported topic in the brief: live market prices and currency conversion to INR | no document covers it |
| Missing evidence: Konkan Marine Supply has catalogue rows but no supply terms or warranty document | — |
