# 0013: Model evals use a file contract with an external scorer

Date: 2026-12-12 · Status: Accepted

## Context

ADR 0007 planned a model eval layer (layer 4) and its "As built" note records that it was not built. A model eval needs cases with answers. If the answers live in this public repo, any model or person can read them, and a later score means less. The answer key is kept in Gullveig, a private golden set repo.

LINKFALL's agents build their own prompts from game state, use `json_schema` output and have their own validator. A scorer that sends its own prompt would test a copy that drifts.

## Decision

We will exchange files with the scorer and keep the gold out of this repo.

- `scripts/gullveig_eval.py` reads a `gullveig-inputs/1` file: case ids and inputs, no answers.
- For each case it builds the view or candidates, calls the real `ModelTactical`, `ModelComms` or `ModelSelector`, and runs `validate_reply`. The selector has no `validate_reply` path, so its reply is valid when it parses and the pick is in range.
- It writes a `gullveig-results/1` file. The header pins the inputs hash, this repo's commit, the SHA-256 of `agents/prompts.py`, the GGUF SHA-256, the llama.cpp build, threads, context size and seed. The last four are recorded as the operator declares them.
- `--scripted` runs the scripted stand-ins, as a baseline with no model.
- Neither project imports the other.

The script calls a loopback model server only. It refuses to read or write case files inside a LINKFALL or Gullveig checkout, and refuses to run with uncommitted changes. A test fails if the golden sets' canary string appears in any tracked file.

Per ADR 0007, model evals run locally and on demand. They don't gate CI until 20 runs show zero variance.

**OWASP Top 10 for LLM Applications 2025:** LLM01, some cases carry hostile channel text on purpose; the reply is recorded and never executed. LLM05, replies go through the same schema and rule checks as in a game. LLM06, no tool or action is added. LLM10, each case has one token cap, one timeout and no retry.

## Alternatives considered

- **Let the scorer call the model with its own prompts.** Considered because Gullveig already runs chat sets. Rejected because it tests a copy of the prompts and skips the validator. Revisit never.
- **Keep the cases in `tests/`.** Considered for simplicity and CI. Rejected because this repo is public. Revisit if the cases are published.
- **Import the scorer as a Python package.** Considered to avoid two file formats. Rejected because it ties the two projects' releases together. Revisit if the contracts change often.
- **Read the server settings from llama-server.** Considered so nothing is typed by hand. Not done: what the server reports was not checked. Revisit after checking it.

## Consequences

- Pro: the eval runs the code that ships, and any score traces to a commit, prompt file and model file.
- Pro: the answer key is never in this repo.
- Con: an eval needs the private set, so nobody else can reproduce a score.
- Con: agent cases only. Whole-mission checks are not built.
- Con: a change to `prompts.py`, including a comment, stops scoring until the set is reviewed again.
- Undo: easy. The `evals` package, one script and their tests. No game code uses them.

Update 2026-12-18: ADR 0014 (Proposed) adds machine shop roles to the same runner, with their own contract and a `--shop` fixture folder.

## Related

0005 (agent contract), 0006 (policy and selector), 0007 (replay and evals), 0010 (model).
