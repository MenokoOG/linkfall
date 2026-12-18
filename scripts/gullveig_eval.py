"""Run the crew over a gullveig-inputs/1 file and write a results file (ADR 0013).

Run from the repo root, with every file outside the repo:

    python scripts/gullveig_eval.py --inputs IN --out OUT --scripted
    python scripts/gullveig_eval.py --inputs IN --out OUT --scripted --shop FIXTURE_DIR
    python scripts/gullveig_eval.py --inputs IN --out OUT --model-url http://127.0.0.1:8090 \
        --gguf models/NAME.gguf --llama-build b12110 --threads 6 --ctx 4096 --seed 1

Machine shop cases (ADR 0014) need --shop, the folder of the shop's fixture files, also outside
the repo. A shop run writes gullveig-results/2, which pins the fixture's hash; a Cinder Ward run
writes gullveig-results/1. The build, thread count, context size and seed are the server's
settings. They are recorded as given; only the GGUF file is hashed here.

Exit: 0 done, 1 refused, 2 model server unreachable, 3 some cases ended in an error.
"""

import argparse
import asyncio
import ipaddress
import sys
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from linkfall.evals.cases import Case, build_case  # noqa: E402 - needs the src path above
from linkfall.evals.crews import EvalCrew, model_eval_crew, scripted_eval_crew  # noqa: E402
from linkfall.evals.errors import EvalError  # noqa: E402
from linkfall.evals.inputs import read_inputs  # noqa: E402
from linkfall.evals.paths import refusal_for  # noqa: E402
from linkfall.evals.pins import file_sha256, git_commit, prompt_hashes  # noqa: E402
from linkfall.evals.results import RunPins, render_results, write_atomic  # noqa: E402
from linkfall.evals.run_case import CaseResult, run_case  # noqa: E402
from linkfall.shop.fixture import Shop, load_shop  # noqa: E402
from linkfall.supervisor.budgets import Budgets  # noqa: E402
from linkfall.supervisor.http_client import HttpModelClient  # noqa: E402
from linkfall.supervisor.modelclient import ModelClient  # noqa: E402

DEFAULT_TIMEOUT_S = 120.0  # the first call after a cold start is much slower than the rest
_SERVER_FLAGS = ("gguf", "llama_build", "threads", "ctx", "seed")


class Server(ModelClient, Protocol):
    async def healthy(self) -> bool: ...


Connect = Callable[[str, float], Server]


def _connect(url: str, timeout_s: float) -> Server:
    return HttpModelClient(url, request_timeout_s=timeout_s)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="gullveig_eval", description="Run the crew over cases.")
    parser.add_argument("--inputs", type=Path, required=True, help="gullveig-inputs/1 file")
    parser.add_argument("--out", type=Path, required=True, help="results file to write")
    crew = parser.add_mutually_exclusive_group(required=True)
    crew.add_argument("--scripted", action="store_true", help="scripted crew, no model")
    crew.add_argument("--model-url", help="llama-server on this machine")
    parser.add_argument("--gguf", type=Path, help="the model file the server loaded")
    parser.add_argument("--llama-build", help="llama.cpp release the server runs")
    parser.add_argument("--threads", type=int, help="the server's thread count")
    parser.add_argument("--ctx", type=int, help="the server's context size")
    parser.add_argument("--seed", type=int, help="the server's seed")
    parser.add_argument("--shop", type=Path, help="machine shop fixture folder, for shop cases")
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT_S, help="seconds per case")
    return parser


def _check_model_flags(args: argparse.Namespace) -> None:
    given = [name for name in _SERVER_FLAGS if getattr(args, name) is not None]
    flags = ", ".join("--" + name.replace("_", "-") for name in _SERVER_FLAGS)
    if args.scripted and given:
        raise EvalError(f"--scripted takes none of {flags}")
    if not args.scripted and len(given) != len(_SERVER_FLAGS):
        raise EvalError(f"a model run needs all of {flags}")
    if not args.timeout > 0:
        raise EvalError("--timeout must be above 0")
    if args.model_url is not None and not _is_loopback(args.model_url):
        raise EvalError("--model-url must be localhost or a loopback address")


def _is_loopback(url: str) -> bool:
    host = urlsplit(url).hostname
    if host == "localhost":
        return True
    try:
        return host is not None and ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _shop(folder: Path | None, *, is_shop: bool) -> Shop | None:
    """Shop cases need the fixture; Cinder Ward cases take none."""
    if is_shop and folder is None:
        raise EvalError("machine shop cases need --shop")
    if not is_shop and folder is not None:
        raise EvalError("--shop is only for machine shop cases")
    return None if folder is None else load_shop(folder)


async def _run_all(cases: Sequence[Case], crew: EvalCrew, timeout_s: float) -> list[CaseResult]:
    rows: list[CaseResult] = []
    for number, case in enumerate(cases, start=1):
        rows.append(await run_case(case, crew, timeout_s))
        state = rows[-1].error or ("answered" if rows[-1].valid else "invalid reply")
        sys.stderr.write(f"[{number}/{len(cases)}] {case.id} {state}\n")
    return rows


def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def main(
    argv: Sequence[str] | None = None,
    *,
    connect: Connect = _connect,
    commit: Callable[[Path], str] = git_commit,
) -> int:
    args = _parser().parse_args(argv)
    try:
        _check_model_flags(args)
        for path in (args.inputs, args.out):
            if (refusal := refusal_for(path)) is not None:
                raise EvalError(refusal)
        inputs = read_inputs(args.inputs.expanduser())
        shop = _shop(args.shop, is_shop=inputs.is_shop)
        cases = [build_case(item, shop) for item in inputs.items]
        head = commit(ROOT)
        budgets = Budgets(timeout_s=args.timeout)
        server: Server | None = None
        fixture = None if shop is None else shop.sha256
        if args.scripted:
            crew = scripted_eval_crew()
            pins = RunPins(
                "scripted", head, prompt_hashes(shop=inputs.is_shop), shop_sha256=fixture
            )
        else:
            server = connect(args.model_url, args.timeout)
            crew = model_eval_crew(server, budgets)
            pins = RunPins(
                "model",
                head,
                prompt_hashes(shop=inputs.is_shop),
                gguf_sha256=file_sha256(args.gguf.expanduser()),
                llama_cpp_build=args.llama_build,
                threads=args.threads,
                ctx=args.ctx,
                seed=args.seed,
                shop_sha256=fixture,
            )
    except (EvalError, ValueError) as exc:
        sys.stderr.write(f"gullveig_eval: {exc}\n")
        return 1

    if server is not None and not asyncio.run(server.healthy()):
        sys.stderr.write(f"gullveig_eval: no healthy model server at {args.model_url}\n")
        return 2

    started_at = _now()
    rows = asyncio.run(_run_all(cases, crew, args.timeout))
    text = render_results(inputs.header, pins, rows, started_at, _now())
    out = args.out.expanduser()
    try:
        write_atomic(out, text)
    except OSError as exc:
        sys.stderr.write(f"gullveig_eval: cannot write {out}: {exc.strerror}\n")
        return 1
    sys.stderr.write(f"{len(rows)} results written to {out}\n")
    return 3 if any(row.error for row in rows) else 0


if __name__ == "__main__":
    raise SystemExit(main())
