# 0016: A scenario catalog, and a shop desk with its own log

Date: 2026-12-25 · Status: Proposed

## Context

The console played one scenario, Cinder Ward, and `web/js/main.js` named it in code. The machine shop (ADR 0014) ran only through the eval runner, so a visitor could not see it. Visitors should be able to pick a scenario, on the hosted demo too (ADR 0012), and follow one request for quote to its route and its price.

ADR 0014 keeps the shop out of the engine: the shop has no turns, no game state and no crew actions. The hosted demo has no model and ships only `.py` files from the package. The shop's eval fixture and cases are private (ADR 0013) and may not appear in this repo.

## Decision

We will list the scenarios in a catalog above the engine, and give the machine shop its own page, routes and log.

- **Catalog.** `linkfall/catalog.py` lists each scenario's name, title, summary, page and kind. `GET /api/scenarios` returns it. Every page links the scenarios in plain HTML, so the links work before the in-browser runtime loads, and a test keeps the pages and the catalog the same. The mission page reads the mission's name from the catalog. `engine.SCENARIOS` still holds missions only.
- **Desk.** `shop/desk.py` works one RFQ end to end with the roles from ADR 0014: a crew member (scripted, or the model when one is configured) does intake, code checks the reply and picks the route, the crew member picks past jobs, and code prices the quote. Each step records who did it. `shop/routing.py` returns the rule that fired as a sentence, with the values it compared.
- **Owner.** Every path ends in `hold_for_owner`. The visitor is the owner and can approve or reject once. That records a decision. Nothing is sent.
- **Log.** `shop/store.py` is an append-only SQLite log with the shape of the range log (ADR 0009): a run header that pins the shop records by hash, then one row per RFQ worked and per decision. The service keeps no run state. Every call rebuilds from the log, so there is no table of live runs to fill and a restart loses nothing. A crew member's own text stays in the log; the page gets the checked result.
- **Demo data.** An invented shop and seven RFQs live in `shop/demo/` as Python modules, written by hand for this page. They use the layout the scripted intake reads. One carries a planted instruction on purpose.
- **Limits.** One timeout per model reply (`LINKFALL_SHOP_TIMEOUT_S`, 120 s by default), no retry, at most two model calls per RFQ, and one RFQ worked at a time.

**OWASP Top 10 for LLM Applications 2025:** the controls of ADR 0014 hold unchanged (LLM01, LLM05, LLM06, LLM10). LLM02, the model sees invented records only. LLM09, the page says the shop and its prices are invented and that a price is an estimate from past jobs.

## Alternatives considered

- **Add the shop to `engine.SCENARIOS` and play it through the turn loop.** Considered to keep one picker and one set of routes. Rejected because it needs fake turns, state and actions, which ADR 0014 already refused. Revisit never.
- **Build the scenario links in script from `/api/scenarios`.** Considered so the list has one source. Rejected because the hosted build takes seconds to start its API, and a first-time visitor would see no way to pick. Revisit if the list grows past what is pleasant to keep in three pages.
- **Keep live runs in a registry, as missions do.** Considered for symmetry. Rejected because abandoned runs fill it (ADR 0012 context) and the log already holds everything. Revisit never.
- **Ship the demo shop as JSON files.** Considered because the eval fixture is JSON. Rejected because the site build ships only `.py` files and `load_shop` refuses folders inside a checkout, on purpose. Revisit if the build learns to ship data files.

## Consequences

- Pro: a visitor can follow a request to its route and price with nothing installed, and see which steps were an agent's and which were code's.
- Pro: the engine, the mission contract and the eval runner are untouched.
- Con: the scenario links live in three HTML files and the catalog; a test is what keeps them in step.
- Con: the scripted intake reads one layout, so the hosted demo can't show a model reading a messy RFQ. The page says so.
- Con: there is no replay or recheck for a shop run yet. The log holds every reply, so one can be added.
- Con: the link setting means nothing in the shop. Nothing can be sent, so there is no autonomy to grant.
- Undo: easy. One page, one router, three shop modules and the catalog.

## Related

0009 (range log), 0012 (hosted demo), 0013 (private sets), 0014 (shop roles).
