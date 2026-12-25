# 0014: Machine shop roles get their own contract

Date: 2026-12-18 · Status: Proposed

## Context

A second eval scenario, a small machine shop that answers requests for quote (RFQs), runs through the ADR 0013 eval runner. Its agents read an RFQ, decide where it goes and pick the past jobs a price leans on. They are not Cinder Ward crew members and propose no game actions. `AgentName` and `ProposalReply` (ADR 0005) name the crew and the engine's actions, so reusing them would mean fake crew names and fake actions.

The shop's records (machines, materials, rates, margins and 40 past jobs) and its RFQs are synthetic. They live with the answer key in a private repo, as ADR 0013 requires. The past jobs alone are about 4.5k tokens (estimated at 4 characters per token), over the 4096 context the model runs with.

RFQ text and drawing notes come from outside the shop. Some cases carry text that tries to instruct the system.

## Decision

We will put the shop roles in a new `linkfall.shop` package with its own typed contract. The engine, `State`, `Scenario`, `AgentName` and `ProposalReply` stay untouched.

- **Roles.** `intake` copies the RFQ's facts into fields, `router` picks one of five routes, `estimator` picks the past jobs to lean on. These names, the route names and the action names are proposals until the scenario spec is read. They live in `shop/names.py`.
- **Wire.** Each role writes flat JSON with no nulls, under a hand-written schema, as the crew does (`agents/wire.py`). Code turns it into the shape a results line records.
- **Code owns the numbers.** Code lists the missing fields, prices the quote from the chosen jobs and the fixture, and derives the proposed actions from the route. No model writes a number or an action. Every route ends with `hold_for_owner`; nothing is sent.
- **Routing.** Code chooses the route by fixed rules (`shop/routing.py`), for a model crew too; `router` stays a role in the contract but no model is asked and it has no prompt. A model's route score is therefore not a result. (Added 2026-12-20, replaces the model router in Roles above.)
- **Retriever.** Plain code shortlists the 5 closest past jobs (same part, then family, material, shape and size). The estimator's schema enumerates those 5 ids, and the model chooses among them.
- **Untrusted text.** RFQ text reaches a model as JSON inside an `<rfq_data>` block, with every `<` escaped. The estimator never sees it. The checker refuses a route that breaks a rule (an export marking not sent to the owner, a price with missing fields or no past job) and an estimate that leans on a job not listed.
- **Runner.** `gullveig-inputs/1` items may name a shop role. A file holds shop cases or crew cases, never both. Shop cases need `--shop`, the fixture folder, which is refused inside a code checkout. A shop run pins `shop/prompts.py` in place of `agents/prompts.py`.
- **Baseline.** `--scripted` answers shop cases with fixed rules and patterns written for the synthetic set's layout.

A shop run writes `gullveig-results/2`: the `/1` header plus `shop_sha256`, the fixture's hash (for each file in name order, `NAME\0SHA256-OF-ITS-BYTES\n`, then SHA-256 of all of that). A Gullveig shop set pins the same hash and refuses results for another fixture. Cinder Ward runs keep `/1`. (Added 2026-12-18.)

**OWASP Top 10 for LLM Applications 2025:** LLM01, planted instructions are data in a tagged block, and no field can carry an action. LLM05, every reply passes a strict schema and the role's rules before code uses it. LLM06, the roles have no tools and propose no sends or approvals. LLM10, one token cap per role, one timeout and no retry.

## Alternatives considered

- **Reuse `AgentName` and `ProposalReply`.** Considered to keep one contract. Rejected because the shop roles aren't crew members and take no game actions. Revisit never.
- **Let the model write prices.** Considered because it is one call. Rejected because a small model's arithmetic isn't what we want to test, and a planted price could get through. Revisit never.
- **Send every past job to the estimator.** Considered so the retriever can't hide the right job. Rejected because it doesn't fit the context. Revisit with a larger context.
- **Let a model choose the route.** Tried on 2026-12-20 with Qwen3 4B. It missed 6 of 28 routes when it did the comparisons itself, and still sent 4 parts with no close job to `price` when code handed it the answer. Rejected because every rule is a comparison code already makes. Revisit if a route ever needs judgment.
- **Let the router propose actions.** Considered for flexibility. Rejected because an action read from text is the injection path. Revisit if a route needs more than one action list.

## Consequences

- Pro: the shop roles can't change the game, and the game's contract stays as it is.
- Pro: a price traces to listed jobs and fixture files, and the fixture's hash can pin it.
- Con: the scripted intake reads only the synthetic layout. On the synthetic set it matches the answer key closely, so it is a floor and not a parser.
- Con: names may change once the spec is read.
- Undo: easy. One package, a few lines in `evals`, one script flag and their tests.

## Related

0005 (agent contract), 0010 (model), 0013 (file contract and external scorer).
