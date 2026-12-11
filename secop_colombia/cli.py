"""Command-line interface for the read-only SECOP Colombia research toolkit.

The CLI is a thin, JSON-only adapter over the core retrieval layer.  Success
payloads are printed exactly as returned by the core (a dictionary); failures
are printed as ``{"ok": false, "error": {...}}`` so they can be parsed by the
same machine clients.  All output is UTF-8.

Exit codes
----------
0   success (or ``--help``)
1   upstream/network failure, incomplete radar or missing core module
2   invalid command-line arguments or invalid core arguments
"""

from __future__ import annotations

import argparse
import importlib
import json
import re
import sys
from typing import Any, Sequence

__all__ = [
    "CoreUnavailableError",
    "ResearchUnavailableError",
    "build_parser",
    "get_core",
    "get_research",
    "is_secop_error",
    "main",
]

# The core lane owns ``secop_colombia.core``; there is no alternate module.
_CORE_MODULE = "secop_colombia.core"
_CORE_FUNCTIONS = ("search_processes", "get_process", "search_contracts", "sources")
# Planning (PAA) and contract-history helpers live in their own module.
_RESEARCH_MODULE = "secop_colombia.research"
_RESEARCH_FUNCTIONS = ("search_paa", "get_contract_history")
MAX_LIMIT = 100
MAX_DETAIL_LIMIT = 200
MAX_OFFSET = 1_000_000
MAX_HISTORY_LIMIT = 30

# ``_core`` and ``_research`` double as caches and as test seams: tests may
# assign fake objects (or set them back to ``None``) without touching import
# machinery.
_core: Any = None
_research: Any = None


class CoreUnavailableError(RuntimeError):
    """Raised when no module exposing the SECOP core interface is available."""


class ResearchUnavailableError(RuntimeError):
    """Raised when no module exposing the SECOP research interface is available."""


class _CliError(Exception):
    def __init__(self, code: int, kind: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.kind = kind


def get_core() -> Any:
    """Return ``secop_colombia.core`` or raise ``CoreUnavailableError``.

    The lookup is lazy so importing this module (and ``--help``) never requires
    the core, network access, or optional dependencies.
    """

    global _core
    if _core is not None:
        return _core

    try:
        module = importlib.import_module(_CORE_MODULE)
    except Exception as exc:
        raise CoreUnavailableError(
            f"SECOP core module {_CORE_MODULE!r} is not available: {exc}"
        ) from exc

    missing = [name for name in _CORE_FUNCTIONS if not hasattr(module, name)]
    if missing:
        raise CoreUnavailableError(
            f"SECOP core module {_CORE_MODULE!r} is missing: {', '.join(missing)}"
        )

    _core = module
    return module


def get_research() -> Any:
    """Return ``secop_colombia.research`` or raise ``ResearchUnavailableError``.

    The lookup is lazy so importing this module (and ``--help``) never requires
    the research module, the core, or network access.
    """

    global _research
    if _research is not None:
        return _research

    try:
        module = importlib.import_module(_RESEARCH_MODULE)
    except Exception as exc:
        raise ResearchUnavailableError(
            f"SECOP research module {_RESEARCH_MODULE!r} is not available: {exc}"
        ) from exc

    missing = [name for name in _RESEARCH_FUNCTIONS if not hasattr(module, name)]
    if missing:
        raise ResearchUnavailableError(
            f"SECOP research module {_RESEARCH_MODULE!r} is missing: "
            f"{', '.join(missing)}"
        )

    _research = module
    return module


def is_secop_error(exc: BaseException, core: Any | None = None) -> bool:
    """Return True only for the core's own ``SecopError`` class."""

    if core is None:
        try:
            core = get_core()
        except Exception:
            return False

    exc_type = getattr(core, "SecopError", None)
    return isinstance(exc_type, type) and isinstance(exc, exc_type)


class _Parser(argparse.ArgumentParser):
    """ArgumentParser that reports errors as exceptions instead of exiting."""

    def error(self, message: str) -> None:  # type: ignore[override]
        raise ValueError(message)


def _bounded_digits(value: str, label: str, minimum: int, maximum: int) -> int:
    if re.fullmatch(r"[0-9]+", value or "") is None:
        raise argparse.ArgumentTypeError(
            f"{label} must be a non-negative integer"
        )
    number = int(value, 10)
    if not minimum <= number <= maximum:
        raise argparse.ArgumentTypeError(
            f"{label} must be between {minimum} and {maximum}"
        )
    return number


def _limit(value: str) -> int:
    return _bounded_digits(value, "limit", 1, MAX_LIMIT)


def _detail_limit(value: str) -> int:
    return _bounded_digits(value, "limit", 1, MAX_DETAIL_LIMIT)


def _offset(value: str) -> int:
    return _bounded_digits(value, "offset", 0, MAX_OFFSET)


def _history_limit(value: str) -> int:
    return _bounded_digits(value, "limit", 1, MAX_HISTORY_LIMIT)


def _year(value: str) -> int:
    return _bounded_digits(value, "year", 2000, 2100)


def _port(value: str) -> int:
    return _bounded_digits(value, "port", 1, 65535)


def build_parser() -> argparse.ArgumentParser:
    parser = _Parser(
        prog="secop",
        description=(
            "Read-only research tools for Colombian public procurement (SECOP). "
            "Results are JSON; errors are JSON on stdout with a non-zero exit code."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Examples:\n"
            "  secop search --text hospital --entity Alcaldia --limit 20\n"
            "  secop search --text exequiales --since 2025-01-01 --until 2025-12-31\n"
            "  secop process SDS-SASI-007-2026 --nit 890201222\n"
            "  secop contracts --contract-id CO1.PCCNTR.8720065\n"
            "  secop paa --text salud --year 2026 --unspsc 85100000\n"
            "  secop history CO1.PCCNTR.8720065 --limit 10\n"
            "  secop radar perfil.json --state barrido.secop-state.json\n"
            "  secop sources\n"
            "  secop serve --host 127.0.0.1 --port 8765\n"
            "\n"
            "Dates use ISO format (YYYY-MM-DD); check the official expediente\n"
            "because exported data can lag behind the SECOP portal."
        ),
    )

    sub = parser.add_subparsers(
        dest="command",
        required=True,
        metavar="{search,process,contracts,paa,history,radar,sources,serve}",
    )

    search = sub.add_parser(
        "search",
        help="search procurement processes",
        description="Search SECOP processes using public filters.",
    )
    search.add_argument("--text", default="", help="free-text query")
    search.add_argument(
        "--text-scope",
        dest="text_scope",
        choices=("any", "title"),
        default="any",
        help="free-text scope: any uses $q; title uses a title substring",
    )
    search.add_argument("--entity", default="", help="contracting entity name")
    search.add_argument("--nit", default="", help="contracting entity NIT")
    search.add_argument("--department", default="", help="department name")
    search.add_argument("--municipality", default="", help="municipality name")
    search.add_argument("--unspsc", default="", help="UNSPSC category code")
    search.add_argument(
        "--unspsc-scope",
        dest="unspsc_scope",
        choices=("principal", "any"),
        default="principal",
        help="UNSPSC scope: principal only or also additional categories",
    )
    search.add_argument("--modality", default="", help="selection modality")
    search.add_argument("--status", default="", help="process status")
    search.add_argument(
        "--min-value",
        dest="min_value",
        default="",
        help="minimum contract value in COP (parsed by the core)",
    )
    search.add_argument(
        "--max-value",
        dest="max_value",
        default="",
        help="maximum contract value in COP (parsed by the core)",
    )
    search.add_argument(
        "--view",
        choices=("compact", "full"),
        default="full",
        help="result detail view (default: full)",
    )
    search.add_argument(
        "--since",
        default="",
        metavar="YYYY-MM-DD",
        help="start date in ISO format (YYYY-MM-DD)",
    )
    search.add_argument(
        "--until",
        default="",
        metavar="YYYY-MM-DD",
        help="end date in ISO format (YYYY-MM-DD)",
    )
    search.add_argument(
        "--limit",
        type=_limit,
        default=20,
        metavar="N",
        help=f"max results (1-{MAX_LIMIT})",
    )
    search.add_argument(
        "--offset",
        type=_offset,
        default=0,
        metavar="N",
        help=f"results to skip (0-{MAX_OFFSET})",
    )

    process = sub.add_parser(
        "process",
        help="show one procurement process",
        description="Fetch a single SECOP process by its reference.",
    )
    process.add_argument("reference", help="SECOP process reference")
    process.add_argument("--nit", default="", help="contracting entity NIT")
    process.add_argument(
        "--limit",
        type=_detail_limit,
        default=30,
        metavar="N",
        help=f"max detail rows (1-{MAX_DETAIL_LIMIT})",
    )

    contracts = sub.add_parser(
        "contracts",
        help="search contracts",
        description="Search SECOP contracts using public filters.",
    )
    contracts.add_argument("--process-id", dest="process_id", default="")
    contracts.add_argument("--contract-id", dest="contract_id", default="")
    contracts.add_argument("--entity", default="")
    contracts.add_argument("--nit", default="")
    contracts.add_argument("--department", default="")
    contracts.add_argument("--municipality", default="")
    contracts.add_argument("--unspsc", default="")
    contracts.add_argument("--modality", default="")
    contracts.add_argument("--status", default="")
    contracts.add_argument(
        "--min-value",
        dest="min_value",
        default="",
        help="minimum contract value in COP (parsed by the core)",
    )
    contracts.add_argument(
        "--max-value",
        dest="max_value",
        default="",
        help="maximum contract value in COP (parsed by the core)",
    )
    contracts.add_argument(
        "--view",
        choices=("compact", "full"),
        default="full",
        help="result detail view (default: full)",
    )
    contracts.add_argument(
        "--limit",
        type=_limit,
        default=20,
        metavar="N",
        help=f"max results (1-{MAX_LIMIT})",
    )
    contracts.add_argument(
        "--offset",
        type=_offset,
        default=0,
        metavar="N",
        help=f"results to skip (0-{MAX_OFFSET})",
    )

    paa = sub.add_parser(
        "paa",
        help="search the annual procurement plan (PAA)",
        description=(
            "Search the annual procurement plan using public filters. "
            "Results come from the research module."
        ),
    )
    paa.add_argument("--text", default="", help="free-text query")
    paa.add_argument("--entity", default="", help="contracting entity name")
    paa.add_argument("--nit", default="", help="contracting entity NIT")
    paa.add_argument(
        "--year",
        type=_year,
        default=None,
        metavar="YYYY",
        help="plan year (2000-2100)",
    )
    paa.add_argument("--unspsc", default="", help="UNSPSC category code")
    paa.add_argument(
        "--limit",
        type=_limit,
        default=20,
        metavar="N",
        help=f"max results (1-{MAX_LIMIT})",
    )
    paa.add_argument(
        "--offset",
        type=_offset,
        default=0,
        metavar="N",
        help=f"results to skip (0-{MAX_OFFSET})",
    )

    history = sub.add_parser(
        "history",
        help="show one contract's history",
        description=(
            "Fetch the amendment/history trail for a single contract. "
            "Results come from the research module."
        ),
    )
    history.add_argument("contract_id", help="SECOP contract identifier")
    history.add_argument(
        "--limit",
        type=_history_limit,
        default=10,
        metavar="N",
        help=f"max history rows (1-{MAX_HISTORY_LIMIT})",
    )

    sub.add_parser(
        "sources",
        help="list data sources and their status",
        description="Describe the public sources used by the toolkit.",
    )

    serve = sub.add_parser(
        "serve",
        help="run the local read-only HTTP API",
        description=(
            "Start the local API. Only loopback hosts are accepted; the API "
            "never binds to a public interface."
        ),
    )
    serve.add_argument("--host", default="127.0.0.1", help="loopback host")
    serve.add_argument("--port", type=_port, default=8765, metavar="N")

    radar = sub.add_parser(
        "radar", help="run or resume independent search lanes from a JSON profile"
    )
    radar.add_argument("config", metavar="CONFIG", help="JSON profile")
    radar.add_argument(
        "--state", required=True, metavar="FILE", help="local JSON checkpoint file"
    )
    radar.add_argument(
        "--max-pages", type=int, default=12, metavar="N",
        help="maximum new pages per lane in this run (default: 12)",
    )

    return parser


def _configure_stdout() -> None:
    reconfigure = getattr(sys.stdout, "reconfigure", None)
    if reconfigure is not None:
        try:
            reconfigure(encoding="utf-8", errors="replace")
        except (OSError, ValueError):  # pragma: no cover - unusual streams
            pass


def _write_json(payload: Any) -> None:
    sys.stdout.write(json.dumps(payload, ensure_ascii=False, indent=2))
    sys.stdout.write("\n")
    sys.stdout.flush()


def _error(kind: str, message: str) -> dict[str, Any]:
    return {"ok": False, "error": {"type": kind, "message": message}}


def _call_core(function: str, **kwargs: Any) -> dict[str, Any]:
    try:
        core = get_core()
    except CoreUnavailableError as exc:
        raise _CliError(1, "internal", str(exc)) from exc

    try:
        result = getattr(core, function)(**kwargs)
    except ValueError as exc:
        raise _CliError(2, "invalid", str(exc)) from exc
    except Exception as exc:
        if is_secop_error(exc, core):
            raise _CliError(1, "upstream", str(exc)) from exc
        raise _CliError(1, "internal", f"{type(exc).__name__}: {exc}") from exc

    if isinstance(result, dict):
        return result
    return {"data": result}


def _is_upstream_error(exc: BaseException, module: Any) -> bool:
    """True when ``exc`` is the module's or the core's ``SecopError``."""

    exc_type = getattr(module, "SecopError", None)
    if isinstance(exc_type, type) and isinstance(exc, exc_type):
        return True
    try:
        core = get_core()
    except Exception:
        return False
    return is_secop_error(exc, core)


def _call_research(function: str, **kwargs: Any) -> dict[str, Any]:
    try:
        research = get_research()
    except ResearchUnavailableError as exc:
        raise _CliError(1, "internal", str(exc)) from exc

    try:
        result = getattr(research, function)(**kwargs)
    except ValueError as exc:
        raise _CliError(2, "invalid", str(exc)) from exc
    except Exception as exc:
        if _is_upstream_error(exc, research):
            raise _CliError(1, "upstream", str(exc)) from exc
        raise _CliError(1, "internal", f"{type(exc).__name__}: {exc}") from exc

    if isinstance(result, dict):
        return result
    return {"data": result}


def _dispatch(args: argparse.Namespace) -> dict[str, Any]:
    if args.command == "search":
        return _call_core(
            "search_processes",
            text=args.text,
            text_scope=args.text_scope,
            entity=args.entity,
            nit=args.nit,
            department=args.department,
            municipality=args.municipality,
            unspsc=args.unspsc,
            unspsc_scope=args.unspsc_scope,
            modality=args.modality,
            status=args.status,
            min_value=args.min_value,
            max_value=args.max_value,
            view=args.view,
            since=args.since,
            until=args.until,
            limit=args.limit,
            offset=args.offset,
        )
    if args.command == "process":
        return _call_core(
            "get_process",
            reference=args.reference,
            nit=args.nit,
            limit=args.limit,
        )
    if args.command == "contracts":
        return _call_core(
            "search_contracts",
            process_id=args.process_id,
            contract_id=args.contract_id,
            entity=args.entity,
            nit=args.nit,
            department=args.department,
            municipality=args.municipality,
            unspsc=args.unspsc,
            modality=args.modality,
            status=args.status,
            min_value=args.min_value,
            max_value=args.max_value,
            view=args.view,
            limit=args.limit,
            offset=args.offset,
        )
    if args.command == "paa":
        return _call_research(
            "search_paa",
            text=args.text,
            entity=args.entity,
            nit=args.nit,
            year=args.year,
            unspsc=args.unspsc,
            limit=args.limit,
            offset=args.offset,
        )
    if args.command == "history":
        return _call_research(
            "get_contract_history",
            contract_id=args.contract_id,
            limit=args.limit,
        )
    if args.command == "radar":
        radar = importlib.import_module("secop_colombia.radar")
        try:
            return radar.run_radar(args.config, args.state, max_pages=args.max_pages)
        except ValueError as exc:
            raise _CliError(2, "invalid", str(exc)) from exc
        except OSError as exc:
            raise _CliError(1, "local_io", str(exc)) from exc
    if args.command == "sources":
        return _call_core("sources")
    raise AssertionError(f"unhandled command: {args.command}")


def _serve(args: argparse.Namespace) -> int:
    try:
        from . import api
    except ImportError:  # pragma: no cover - direct script execution
        import api  # type: ignore[no-redef]

    try:
        return api.serve(args.host, args.port)
    except ValueError as exc:
        _write_json(_error("usage", str(exc)))
        return 2
    except KeyboardInterrupt:  # pragma: no cover - interactive
        return 0


def main(argv: Sequence[str] | None = None) -> int:
    """Run the CLI and return an exit code (does not call ``sys.exit``)."""

    _configure_stdout()
    parser = build_parser()

    try:
        args = parser.parse_args(list(argv) if argv is not None else None)
    except SystemExit as exc:  # ``--help`` and ``--version``
        return int(exc.code or 0)
    except ValueError as exc:
        _write_json(_error("usage", str(exc)))
        return 2

    if args.command == "serve":
        return _serve(args)

    try:
        payload = _dispatch(args)
    except _CliError as exc:
        _write_json(_error(exc.kind, str(exc)))
        return exc.code

    _write_json(payload)
    # Preserve partial evidence, while making incomplete runs detectable
    # through the shell exit status.
    if (
        args.command in {"history", "radar"}
        and isinstance(payload, dict)
        and payload.get("ok") is False
    ):
        return 1
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
