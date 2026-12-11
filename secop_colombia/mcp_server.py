"""Optional MCP (Model Context Protocol) server for SECOP Colombia.

The server exposes six read-only tools over stdio:

* ``search_processes``
* ``get_process``
* ``search_contracts``
* ``search_paa``
* ``get_contract_history``
* ``sources``

It deliberately imports the official SDK lazily so the rest of the package works
without the optional ``mcp`` dependency.  Nothing is written to stdout except the
MCP protocol itself; diagnostics go to stderr.
"""

from __future__ import annotations

import sys
from typing import Any, Sequence

try:  # normal package import
    from . import cli as _cli
except ImportError:  # pragma: no cover - direct script execution
    import cli as _cli  # type: ignore[no-redef]

__all__ = ["build_server", "main"]

_TOOL_NAMES = (
    "search_processes",
    "get_process",
    "search_contracts",
    "search_paa",
    "get_contract_history",
    "sources",
)

_INSTRUCTIONS = (
    "Read-only research tools for Colombian public procurement (SECOP). "
    "Use these tools to search processes, contracts and annual procurement "
    "plans, to inspect a contract's history, and to discover source metadata. "
    "Do not use them to submit bids or write to SECOP. Results can lag behind "
    "the official SECOP portal; confirm critical dates and requirements in the "
    "official expediente before acting."
)


def _invoke(function: str, **kwargs: Any) -> dict[str, Any]:
    core = _cli.get_core()
    result = getattr(core, function)(**kwargs)
    if isinstance(result, dict):
        return result
    return {"data": result}


def _invoke_research(function: str, **kwargs: Any) -> dict[str, Any]:
    research = _cli.get_research()
    result = getattr(research, function)(**kwargs)
    if isinstance(result, dict):
        return result
    return {"data": result}


# The tool functions are defined at module level so their signatures and
# docstrings are introspectable; they are registered in ``build_server``.


def search_processes(
    text: str = "",
    entity: str = "",
    nit: str = "",
    department: str = "",
    municipality: str = "",
    unspsc: str = "",
    modality: str = "",
    status: str = "",
    min_value: str = "",
    max_value: str = "",
    view: str = "full",
    since: str = "",
    until: str = "",
    limit: int = 20,
    offset: int = 0,
    text_scope: str = "any",
    unspsc_scope: str = "principal",
) -> dict[str, Any]:
    """Search SECOP processes. Text uses Socrata $q across fields, not just titles.

    Set text_scope='title' to search only nombre_del_procedimiento. Set
    unspsc_scope='any' to include exact additional-category matches. Try
    singular/plural variants. Count is for the current page.
    """

    return _invoke(
        "search_processes",
        text=text,
        text_scope=text_scope,
        entity=entity,
        nit=nit,
        department=department,
        municipality=municipality,
        unspsc=unspsc,
        unspsc_scope=unspsc_scope,
        modality=modality,
        status=status,
        min_value=min_value,
        max_value=max_value,
        view=view,
        since=since,
        until=until,
        limit=limit,
        offset=offset,
    )


def get_process(reference: str, nit: str = "", limit: int = 30) -> dict[str, Any]:
    """Fetch one SECOP procurement process by reference."""

    return _invoke("get_process", reference=reference, nit=nit, limit=limit)


def search_contracts(
    process_id: str = "",
    contract_id: str = "",
    entity: str = "",
    nit: str = "",
    department: str = "",
    municipality: str = "",
    unspsc: str = "",
    modality: str = "",
    status: str = "",
    min_value: str = "",
    max_value: str = "",
    view: str = "full",
    limit: int = 20,
    offset: int = 0,
) -> dict[str, Any]:
    """Search SECOP contracts. Use full view for the published description and supplier name.

    Supplier document numbers are omitted in both views.
    """

    return _invoke(
        "search_contracts",
        process_id=process_id,
        contract_id=contract_id,
        entity=entity,
        nit=nit,
        department=department,
        municipality=municipality,
        unspsc=unspsc,
        modality=modality,
        status=status,
        min_value=min_value,
        max_value=max_value,
        view=view,
        limit=limit,
        offset=offset,
    )


def search_paa(
    text: str = "",
    entity: str = "",
    nit: str = "",
    year: int | None = None,
    unspsc: str = "",
    limit: int = 20,
    offset: int = 0,
) -> dict[str, Any]:
    """Search the SECOP annual procurement plan (PAA). Count is for the current page.

    Check has_more and scan_truncated; zero matches do not prove nonpublication.
    """

    return _invoke_research(
        "search_paa",
        text=text,
        entity=entity,
        nit=nit,
        year=year,
        unspsc=unspsc,
        limit=limit,
        offset=offset,
    )


def get_contract_history(contract_id: str, limit: int = 10) -> dict[str, Any]:
    """Fetch the amendment/history trail for a single SECOP contract."""

    return _invoke_research(
        "get_contract_history", contract_id=contract_id, limit=limit
    )


def sources() -> dict[str, Any]:
    """List the public data sources and their availability."""

    return _invoke("sources")


def _require_sdk() -> Any:
    try:
        from mcp.server.fastmcp import FastMCP
    except ImportError as exc:  # pragma: no cover - depends on environment
        raise RuntimeError(
            "the optional 'mcp' SDK is required for secop-mcp; "
            "install it with: pip install 'secop-colombia[mcp]'"
        ) from exc
    return FastMCP


def _tool_annotations() -> Any:
    """Official MCP hints; the catalog itself carries no read-only metadata."""

    from mcp.types import ToolAnnotations

    return ToolAnnotations(
        readOnlyHint=True,
        destructiveHint=False,
        idempotentHint=True,
        openWorldHint=True,
    )


def build_server() -> Any:
    """Build a FastMCP server with the six SECOP tools registered."""

    FastMCP = _require_sdk()
    annotations = _tool_annotations()
    server = FastMCP("secop-colombia", instructions=_INSTRUCTIONS)
    server.tool(
        name="search_processes",
        description=search_processes.__doc__,
        annotations=annotations,
    )(search_processes)
    server.tool(
        name="get_process",
        description=get_process.__doc__,
        annotations=annotations,
    )(get_process)
    server.tool(
        name="search_contracts",
        description=search_contracts.__doc__,
        annotations=annotations,
    )(search_contracts)
    server.tool(
        name="search_paa",
        description=search_paa.__doc__,
        annotations=annotations,
    )(search_paa)
    server.tool(
        name="get_contract_history",
        description=get_contract_history.__doc__,
        annotations=annotations,
    )(get_contract_history)
    server.tool(
        name="sources",
        description=sources.__doc__,
        annotations=annotations,
    )(sources)
    return server


def main(argv: Sequence[str] | None = None) -> int:
    """Run the MCP server over stdio.

    ``argv`` is accepted for symmetry with the other entry points but is not
    used: MCP configuration is provided by the client that launches the process.
    """

    del argv  # MCP servers are configured by the client, not by CLI flags.
    try:
        server = build_server()
    except RuntimeError as exc:
        print(f"secop-mcp: {exc}", file=sys.stderr, flush=True)
        return 2

    server.run(transport="stdio")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
