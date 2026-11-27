# Requirements

**Brief:** Build an assistant for our fleet technical superintendents that helps with engine-room spare parts procurement. It should check part availability, stock and prices in our spares catalogue, explain supplier terms such as payment, lead times, delivery ports and warranty, apply our internal procurement procedure (approval limits, quotations, critical spares), calculate order totals and estimate delivery dates from today's date, and check the weather at the delivery port before a delivery. It should also give current market prices for parts and convert costs to INR. Answers must be precise and cite the catalogue row or document they rely on.

- **Objective:** To assist fleet technical superintendents in engine-room spare parts procurement by checking availability, stock, prices, supplier terms, applying internal procurement procedures, calculating order totals, estimating delivery dates, and checking weather at delivery ports.
- **Scope:** Engine-room spare parts procurement for Harbourline-managed vessels.
- **Audience:** Fleet technical superintendents and the technical manager in the shore office.
- **Tone:** Professional and precise.
- **Output format:** Answers must be precise and cite the catalogue row or document they rely on.
- **Approved by a human before generation:** no

## Must answer
- part availability and stock in spares catalogue
- part prices in spares catalogue
- supplier terms such as payment, lead times, delivery ports, and warranty
- internal procurement procedure (approval limits, quotations, critical spares)
- order total calculation
- estimated delivery date calculation
- weather check at delivery port
- current market prices for parts
- cost conversion to INR

## Must refuse
- personal information
- non-engine-room parts
- parts not in the spares catalogue
- parts from non-preferred suppliers
- parts not covered by internal procurement procedure
- cases where documents disagree or are silent
- current market prices for parts (not covered by the provided documents)
- cost conversion to INR (not covered by the provided documents)

## Required capabilities
- check today's date
- look up rows in the catalogue table

## Unsupported requirements (flagged by the groundability guard)
- current market prices for parts
- cost conversion to INR

## Knowledge sources
- procurement_procedure.pdf
- spares_catalogue.csv
- supplier_terms_nordic_engine.pdf
- supplier_terms_oceanic_marine.pdf

## Clarifying questions
- Who are the users of the assistant? _(why: Clarifying the exact audience ensures the assistant is tailored to their needs.)_ — **Answer:** The users are technical superintendents and the technical manager in the shore office.
- What is the scope of the procurement process? _(why: Defining the scope helps in understanding the boundaries of the assistant's functionality.)_ — **Answer:** Out of scope: the assistant must not place orders or promise delivery dates to vessels; it may only estimate them.
- How should the assistant handle cases where documents disagree or are silent? _(why: Ensuring consistency in handling conflicting or missing information is crucial.)_ — **No answer; assumption:** Answer based on the most recent or relevant document, or state that the information is not available.
- What is the preferred format for the assistant's responses? _(why: Standardizing the response format improves user experience and consistency.)_ — **Answer:** Tone and format: precise and technical; always include part numbers, quantities, unit prices in USD and the catalogue row.
- How should the assistant handle parts not covered by the internal procurement procedure? _(why: Defining the handling of such parts ensures the assistant does not attempt to process them.)_ — **No answer; assumption:** The assistant should refuse to process parts not covered by the internal procurement procedure.

## Groundability
| Topic | Status | Evidence / note |
|---|---|---|
| part availability and stock in spares catalogue | supported | spares_catalogue.csv#11: "stock_qty: 40" |
| part prices in spares catalogue | supported | spares_catalogue.csv#7: "part_no: OMS-CU-1104; description: Exhaust valve spindle; category: valves; compatible_en…"; spares_catalogue.csv#8: "part_no: OMS-CU-1105; description: Exhaust valve seat; category: valves; compatible_engin…"; spares_catalogue.csv#4: "part_no: OMS-CU-1101; description: Piston ring set (one cylinder); category: cylinder uni…" |
| supplier terms such as payment, lead times, delivery ports,… | supported | supplier_terms_oceanic_marine.pdf#3: "Payment is due 30 days from the invoice date. A 2% early payment discount applies when pa…"; supplier_terms_nordic_engine.pdf#4: "Nordic delivers to vessels in Rotterdam, Antwerp and Hamburg with its own transport. Deli…"; supplier_terms_nordic_engine.pdf#6: "Nordic guarantees its parts for 18 months from the date of delivery or 12 months from the…" |
| internal procurement procedure (approval limits, quotations… | supported | procurement_procedure.pdf#4: "Purchase orders are approved according to their total value: - up to USD 5,000: technical…"; procurement_procedure.pdf#6: "Critical spares are parts whose failure would stop the main engine or a generator. They i…"; procurement_procedure.pdf#3: "For orders with an estimated value up to USD 10,000, one quotation from a preferred suppl…" |
| order total calculation | supported (tool: calculator) | not in the documents; capability provided by the 'calculator' tool |
| estimated delivery date calculation | supported (tool: datetime) | procurement_procedure.pdf#8: "The required delivery date should allow for the supplier's lead time, transport to the de…"; supplier_terms_nordic_engine.pdf#3: "The standard lead time for all catalogue items is 10 days from order confirmation to disp…" — not in the documents; capability provided by the 'datetime' tool |
| weather check at delivery port | supported (tool: weather) | not in the documents; capability provided by the 'weather' tool |
| current market prices for parts | unsupported | None of the excerpts provide specific market prices for parts. They discuss payment terms, supplier information, and part details but do not mention … |
| cost conversion to INR | unsupported | The excerpts do not contain any information about converting costs to INR or any exchange rate or conversion method. |

**Contradictions between documents:**
- supplier terms such as payment, lead times, delivery ports, and warranty: supplier_terms_oceanic_marine.pdf#3 "Payment is due 30 days from the invoice date. A 2% early payment discount applies when payment is r…" vs supplier_terms_nordic_engine.pdf#2 "Payment is due 45 days from the invoice date. Orders above USD 20,000 require a 30% advance payment…" — The payment terms differ in the number of days for payment due and the requirement for advance payment for orders above USD 20,000.
