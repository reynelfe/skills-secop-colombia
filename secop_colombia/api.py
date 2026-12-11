"""Local, loopback-only HTTP API for the SECOP Colombia research toolkit.

Design constraints (deliberately narrow):

* Standard library only (``http.server``).
* Binds to loopback addresses only; public binds are refused before a socket is
  opened.
* GET-only, JSON UTF-8, no CORS headers, no arbitrary URL proxying, no writes.
* Query parameters are allow-listed per endpoint; unknown or duplicated keys and
  invalid integers are rejected with ``400``.
* ``/openapi.json`` describes the API that is actually served.
"""

from __future__ import annotations

import argparse
import ipaddress
import json
import os
import re
import sys
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Mapping, Sequence

try:  # normal package import
    from . import cli as _cli
except ImportError:  # pragma: no cover - direct script execution
    import cli as _cli  # type: ignore[no-redef]

__all__ = [
    "DEFAULT_HOST",
    "DEFAULT_PORT",
    "build_openapi",
    "create_server",
    "main",
    "serve",
]

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8765
API_VERSION = "0.2.0"
MAX_LIMIT = 100
MAX_DETAIL_LIMIT = 200
MAX_OFFSET = 1_000_000
MAX_HISTORY_LIMIT = 30

_SEARCH_PARAMS = (
    "text",
    "text_scope",
    "entity",
    "nit",
    "department",
    "municipality",
    "unspsc",
    "unspsc_scope",
    "modality",
    "status",
    "min_value",
    "max_value",
    "view",
    "since",
    "until",
    "limit",
    "offset",
)
_PROCESS_PARAMS = ("reference", "nit", "limit")
_CONTRACT_PARAMS = (
    "process_id",
    "contract_id",
    "entity",
    "nit",
    "department",
    "municipality",
    "unspsc",
    "modality",
    "status",
    "min_value",
    "max_value",
    "view",
    "limit",
    "offset",
)
_PAA_PARAMS = ("text", "entity", "nit", "year", "unspsc", "limit", "offset")
_HISTORY_PARAMS = ("contract_id", "limit")
VIEW_VALUES = ("compact", "full")
TEXT_SCOPE_VALUES = ("any", "title")
UNSPSC_SCOPE_VALUES = ("principal", "any")


class _BadRequest(ValueError):
    def __init__(self, kind: str, message: str) -> None:
        super().__init__(message)
        self.kind = kind


class _UpstreamError(RuntimeError):
    pass


class _Forbidden(Exception):
    def __init__(self, kind: str, message: str) -> None:
        super().__init__(message)
        self.kind = kind


def _error(kind: str, message: str) -> dict[str, Any]:
    return {"ok": False, "error": {"type": kind, "message": message}}


def _research_upstream_error(exc: BaseException, research: Any) -> bool:
    """True when ``exc`` is the research module's or the core's SecopError."""

    if _cli.is_secop_error(exc, research):
        return True
    try:
        core = _cli.get_core()
    except Exception:
        return False
    return _cli.is_secop_error(exc, core)


def _parse_query(query: str) -> dict[str, str]:
    try:
        pairs = urllib.parse.parse_qsl(
            query,
            keep_blank_values=True,
            strict_parsing=False,
            encoding="utf-8",
            errors="strict",
        )
    except (UnicodeDecodeError, ValueError) as exc:
        raise _BadRequest("invalid_query", f"malformed query string: {exc}") from exc

    params: dict[str, str] = {}
    for key, value in pairs:
        if key in params:
            raise _BadRequest("invalid_query", f"duplicate query parameter: {key}")
        params[key] = value
    return params


def _reject_unknown(params: Mapping[str, str], allowed: Sequence[str]) -> None:
    unknown = sorted(set(params) - set(allowed))
    if unknown:
        raise _BadRequest(
            "invalid_query", f"unknown query parameter(s): {', '.join(unknown)}"
        )


def _int_param(
    params: Mapping[str, str], name: str, default: int, minimum: int, maximum: int
) -> int:
    if name not in params:
        return default
    raw = params[name]
    if re.fullmatch(r"[0-9]+", raw or "") is None:
        raise _BadRequest(
            "invalid_query", f"'{name}' must be a non-negative integer"
        )
    value = int(raw, 10)
    if not minimum <= value <= maximum:
        raise _BadRequest(
            "invalid_query", f"'{name}' must be between {minimum} and {maximum}"
        )
    return value


def _view_param(params: Mapping[str, str]) -> str:
    value = params.get("view", "full")
    if value not in VIEW_VALUES:
        raise _BadRequest(
            "invalid_query",
            f"'view' must be one of: {', '.join(VIEW_VALUES)}",
        )
    return value


def _optional_int_param(
    params: Mapping[str, str], name: str, minimum: int, maximum: int
) -> int | None:
    if name not in params or params[name] == "":
        return None
    raw = params[name]
    if re.fullmatch(r"[0-9]+", raw or "") is None:
        raise _BadRequest(
            "invalid_query", f"'{name}' must be a non-negative integer"
        )
    value = int(raw, 10)
    if not minimum <= value <= maximum:
        raise _BadRequest(
            "invalid_query", f"'{name}' must be between {minimum} and {maximum}"
        )
    return value


def _loopback_host(host: str) -> str:
    """Normalize and validate a loopback bind address.

    ``localhost`` maps to ``127.0.0.1``.  IPv4 loopback addresses are accepted;
    everything else (including ``0.0.0.0``, LAN addresses, hostnames and IPv6)
    is refused because the API is intentionally local-only.
    """

    if not isinstance(host, str) or not host.strip():
        raise ValueError("host must be a loopback address")
    candidate = host.strip()
    if candidate.lower() == "localhost":
        return "127.0.0.1"
    try:
        address = ipaddress.ip_address(candidate)
    except ValueError as exc:
        raise ValueError(
            "host must be localhost or a loopback IPv4 address (for example 127.0.0.1)"
        ) from exc
    if address.version != 4:
        raise ValueError(
            "only IPv4 loopback addresses are supported (for example 127.0.0.1)"
        )
    if not address.is_loopback:
        raise ValueError(
            f"refusing to bind to non-loopback address {candidate!r}; "
            "this API is local-only"
        )
    return str(address)


def _validate_port(port: int, *, allow_zero: bool) -> int:
    if not isinstance(port, int) or isinstance(port, bool):
        raise ValueError("port must be an integer")
    minimum = 0 if allow_zero else 1
    if not minimum <= port <= 65535:
        raise ValueError(f"port must be between {minimum} and 65535")
    return port


def build_openapi(host: str = DEFAULT_HOST, port: int = DEFAULT_PORT) -> dict[str, Any]:
    """Return an OpenAPI 3.0 document for the endpoints served by this module."""

    host = _loopback_host(host)
    port = _validate_port(port, allow_zero=True)
    server_url = f"http://{host}:{port}"

    generic_object = {"type": "object", "additionalProperties": True}
    error_schema = {"$ref": "#/components/schemas/Error"}

    def ok(description: str) -> dict[str, Any]:
        return {
            "description": description,
            "content": {"application/json": {"schema": generic_object}},
        }

    def fail(description: str) -> dict[str, Any]:
        return {
            "description": description,
            "content": {"application/json": {"schema": error_schema}},
        }

    def parameter(
        name: str,
        description: str,
        *,
        schema_type: str = "string",
        required: bool = False,
        **schema: Any,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "name": name,
            "in": "query",
            "required": required,
            "description": description,
            "schema": {"type": schema_type, **schema},
        }
        return payload

    common_errors = {
        "400": fail("Invalid or unknown query parameters."),
        "500": fail("Unexpected local error."),
        "502": fail("The upstream public source failed or returned an error."),
    }

    return {
        "openapi": "3.0.3",
        "info": {
            "title": "SECOP Colombia Local Research API",
            "version": API_VERSION,
            "description": (
                "Read-only, loopback-only access to Colombian public procurement "
                "data. No writes, no credentials, no CORS and no arbitrary URL "
                "fetching."
            ),
        },
        "servers": [{"url": server_url, "description": "Local loopback server"}],
        "tags": [
            {"name": "system", "description": "Liveness and discovery."},
            {"name": "processes", "description": "Procurement processes."},
            {"name": "contracts", "description": "Awarded contracts."},
            {
                "name": "research",
                "description": "Annual procurement plans and contract history.",
            },
        ],
        "paths": {
            "/health": {
                "get": {
                    "tags": ["system"],
                    "operationId": "health",
                    "summary": "Liveness probe",
                    "responses": {"200": ok("Service is running.")},
                }
            },
            "/sources": {
                "get": {
                    "tags": ["system"],
                    "operationId": "sources",
                    "summary": "Describe public data sources",
                    "responses": {
                        "200": ok("Source catalogue and availability."),
                        "500": common_errors["500"],
                        "502": common_errors["502"],
                    },
                }
            },
            "/processes": {
                "get": {
                    "tags": ["processes"],
                    "operationId": "search_processes",
                    "summary": "Search procurement processes",
                    "parameters": [
                        parameter("text", "Free-text query."),
                        parameter(
                            "text_scope",
                            "Free-text scope: any uses Socrata $q; title searches only the title.",
                            enum=list(TEXT_SCOPE_VALUES),
                            default="any",
                        ),
                        parameter("entity", "Contracting entity name."),
                        parameter("nit", "Contracting entity NIT."),
                        parameter("department", "Department name."),
                        parameter("municipality", "Municipality name."),
                        parameter("unspsc", "UNSPSC category code."),
                        parameter(
                            "unspsc_scope",
                            "UNSPSC scope: principal only or also exact additional categories.",
                            enum=list(UNSPSC_SCOPE_VALUES),
                            default="principal",
                        ),
                        parameter("modality", "Selection modality."),
                        parameter("status", "Process status."),
                        parameter(
                            "min_value",
                            "Minimum contract value in COP; parsed by the core.",
                        ),
                        parameter(
                            "max_value",
                            "Maximum contract value in COP; parsed by the core.",
                        ),
                        parameter(
                            "view",
                            "Result detail view (default full).",
                            enum=list(VIEW_VALUES),
                            default="full",
                        ),
                        parameter("since", "Start date in ISO format (YYYY-MM-DD)."),
                        parameter("until", "End date in ISO format (YYYY-MM-DD)."),
                        parameter(
                            "limit",
                            "Maximum number of results (default 20).",
                            schema_type="integer",
                            minimum=1,
                            maximum=MAX_LIMIT,
                            default=20,
                        ),
                        parameter(
                            "offset",
                            "Number of results to skip (default 0).",
                            schema_type="integer",
                            minimum=0,
                            maximum=MAX_OFFSET,
                            default=0,
                        ),
                    ],
                    "responses": {
                        "200": ok("Matching processes."),
                        **common_errors,
                    },
                }
            },
            "/process": {
                "get": {
                    "tags": ["processes"],
                    "operationId": "get_process",
                    "summary": "Fetch one procurement process",
                    "parameters": [
                        parameter(
                            "reference",
                            "SECOP process reference.",
                            required=True,
                        ),
                        parameter("nit", "Contracting entity NIT."),
                        parameter(
                            "limit",
                            "Maximum detail rows (default 30).",
                            schema_type="integer",
                            minimum=1,
                            maximum=MAX_DETAIL_LIMIT,
                            default=30,
                        ),
                    ],
                    "responses": {
                        "200": ok("Process detail."),
                        **common_errors,
                    },
                }
            },
            "/contracts": {
                "get": {
                    "tags": ["contracts"],
                    "operationId": "search_contracts",
                    "summary": "Search contracts",
                    "parameters": [
                        parameter("process_id", "Process identifier."),
                        parameter("contract_id", "Contract identifier."),
                        parameter("entity", "Contracting entity name."),
                        parameter("nit", "Contracting entity NIT."),
                        parameter("department", "Department name."),
                        parameter("municipality", "Municipality name."),
                        parameter("unspsc", "UNSPSC category code."),
                        parameter("modality", "Selection modality."),
                        parameter("status", "Contract status."),
                        parameter(
                            "min_value",
                            "Minimum contract value in COP; parsed by the core.",
                        ),
                        parameter(
                            "max_value",
                            "Maximum contract value in COP; parsed by the core.",
                        ),
                        parameter(
                            "view",
                            "Result detail view (default full).",
                            enum=list(VIEW_VALUES),
                            default="full",
                        ),
                        parameter(
                            "limit",
                            "Maximum number of results (default 20).",
                            schema_type="integer",
                            minimum=1,
                            maximum=MAX_LIMIT,
                            default=20,
                        ),
                        parameter(
                            "offset",
                            "Number of results to skip (default 0).",
                            schema_type="integer",
                            minimum=0,
                            maximum=MAX_OFFSET,
                            default=0,
                        ),
                    ],
                    "responses": {
                        "200": ok("Matching contracts."),
                        **common_errors,
                    },
                }
            },
            "/paa": {
                "get": {
                    "tags": ["research"],
                    "operationId": "search_paa",
                    "summary": "Search the annual procurement plan (PAA)",
                    "parameters": [
                        parameter("text", "Free-text query."),
                        parameter("entity", "Contracting entity name."),
                        parameter("nit", "Contracting entity NIT."),
                        parameter(
                            "year",
                            "Plan year, 2000-2100 (optional).",
                            schema_type="integer",
                            minimum=2000,
                            maximum=2100,
                            nullable=True,
                        ),
                        parameter("unspsc", "UNSPSC category code."),
                        parameter(
                            "limit",
                            "Maximum number of results (default 20).",
                            schema_type="integer",
                            minimum=1,
                            maximum=MAX_LIMIT,
                            default=20,
                        ),
                        parameter(
                            "offset",
                            "Number of results to skip (default 0).",
                            schema_type="integer",
                            minimum=0,
                            maximum=MAX_OFFSET,
                            default=0,
                        ),
                    ],
                    "responses": {
                        "200": ok("Matching annual procurement plan rows."),
                        **common_errors,
                    },
                }
            },
            "/contract-history": {
                "get": {
                    "tags": ["research"],
                    "operationId": "get_contract_history",
                    "summary": "Fetch the history trail of one contract",
                    "parameters": [
                        parameter(
                            "contract_id",
                            "SECOP contract identifier.",
                            required=True,
                        ),
                        parameter(
                            "limit",
                            "Maximum history rows (default 10).",
                            schema_type="integer",
                            minimum=1,
                            maximum=MAX_HISTORY_LIMIT,
                            default=10,
                        ),
                    ],
                    "responses": {
                        "200": ok("Contract history rows."),
                        **common_errors,
                    },
                }
            },
            "/openapi.json": {
                "get": {
                    "tags": ["system"],
                    "operationId": "openapi",
                    "summary": "This OpenAPI description",
                    "responses": {"200": ok("OpenAPI document.")},
                }
            },
        },
        "components": {
            "schemas": {
                "Error": {
                    "type": "object",
                    "required": ["ok", "error"],
                    "additionalProperties": False,
                    "properties": {
                        "ok": {"type": "boolean", "enum": [False]},
                        "error": {
                            "type": "object",
                            "required": ["type", "message"],
                            "additionalProperties": False,
                            "properties": {
                                "type": {"type": "string"},
                                "message": {"type": "string"},
                            },
                        },
                    },
                }
            }
        },
    }


class SecopRequestHandler(BaseHTTPRequestHandler):
    """GET-only JSON handler for the local SECOP API."""

    protocol_version = "HTTP/1.1"
    server_version = "secop-api/0.2"
    sys_version = ""

    # -- plumbing ---------------------------------------------------------

    def log_message(self, fmt: str, *args: Any) -> None:  # noqa: A003
        if os.environ.get("SECOP_API_LOG") == "1":
            super().log_message(fmt, *args)

    def _send_json(
        self,
        status: int,
        payload: Mapping[str, Any] | list[Any],
        extra_headers: Mapping[str, str] | None = None,
    ) -> None:
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode(
            "utf-8"
        )
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Connection", "close")
        for key, value in (extra_headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)
        self.close_connection = True

    def _send_error(self, status: int, kind: str, message: str) -> None:
        self._send_json(status, _error(kind, message))

    # -- DNS-rebinding / cross-origin guard -------------------------------

    def _check_request_trust(self) -> None:
        """Validate Host and Origin against the actual bound endpoint.

        A loopback bind alone does not stop a browser on the same machine from
        being used as a DNS-rebinding proxy.  Therefore the Host header must
        name the bound address (or ``localhost``) with the real port, and any
        Origin header must be that same local origin.
        """

        server_host, server_port = self.server.server_address[:2]
        allowed_hosts = {str(server_host).lower(), "localhost"}
        port = int(server_port)

        hosts = self.headers.get_all("Host") or []
        if len(hosts) > 1:
            raise _Forbidden("invalid_host", "multiple Host headers")
        host_value = hosts[0].strip() if hosts else None

        if host_value is None and self.request_version != "HTTP/1.0":
            raise _Forbidden("host_required", "Host header is required")

        if host_value is not None:
            try:
                parsed_host = urllib.parse.urlsplit("//" + host_value)
                hostname = parsed_host.hostname
                host_port = parsed_host.port
            except ValueError as exc:
                raise _Forbidden(
                    "invalid_host", f"malformed Host header: {exc}"
                ) from exc
            if (
                not hostname
                or parsed_host.username is not None
                or parsed_host.password is not None
                or parsed_host.path not in ("", "/")
                or parsed_host.query
                or parsed_host.fragment
            ):
                raise _Forbidden("invalid_host", "malformed Host header")
            if host_port is None:
                raise _Forbidden(
                    "invalid_host", "Host header must include the server port"
                )
            if hostname.lower() not in allowed_hosts or host_port != port:
                raise _Forbidden(
                    "forbidden_host",
                    "Host header does not match the bound loopback endpoint",
                )

        origins = self.headers.get_all("Origin") or []
        if len(origins) > 1:
            raise _Forbidden("invalid_origin", "multiple Origin headers")
        if origins:
            origin = origins[0].strip()
            try:
                parsed_origin = urllib.parse.urlsplit(origin)
                origin_host = parsed_origin.hostname
                origin_port = parsed_origin.port
            except ValueError as exc:
                raise _Forbidden(
                    "invalid_origin", f"malformed Origin header: {exc}"
                ) from exc
            if (
                origin == "null"
                or parsed_origin.scheme.lower() != "http"
                or parsed_origin.username is not None
                or parsed_origin.password is not None
                or origin_host is None
                or origin_host.lower() not in allowed_hosts
                or origin_port != port
                or parsed_origin.path not in ("", "/")
                or parsed_origin.query
                or parsed_origin.fragment
            ):
                raise _Forbidden(
                    "forbidden_origin",
                    "Origin is not the local loopback API",
                )

    def _enforce_request_trust(self) -> bool:
        try:
            self._check_request_trust()
        except _Forbidden as exc:
            status = 400 if exc.kind == "host_required" else 403
            self._send_error(status, exc.kind, str(exc))
            return False
        return True

    # -- routing ----------------------------------------------------------

    def do_GET(self) -> None:  # noqa: N802
        if not self._enforce_request_trust():
            return

        try:
            parts = urllib.parse.urlsplit(self.path)
        except ValueError as exc:
            self._send_error(400, "invalid_query", f"malformed request target: {exc}")
            return

        if parts.scheme or parts.netloc:
            self._send_error(
                400, "invalid_request", "absolute request targets are not supported"
            )
            return

        try:
            params = _parse_query(parts.query)
        except _BadRequest as exc:
            self._send_error(400, exc.kind, str(exc))
            return

        try:
            if parts.path == "/health":
                _reject_unknown(params, ())
                self._send_json(
                    200,
                    {
                        "status": "ok",
                        "service": "secop-colombia-local-api",
                        "version": API_VERSION,
                    },
                )
            elif parts.path == "/sources":
                _reject_unknown(params, ())
                self._send_core("sources", {})
            elif parts.path == "/processes":
                self._search_processes(params)
            elif parts.path == "/process":
                self._get_process(params)
            elif parts.path == "/contracts":
                self._search_contracts(params)
            elif parts.path == "/paa":
                self._search_paa(params)
            elif parts.path == "/contract-history":
                self._get_contract_history(params)
            elif parts.path == "/openapi.json":
                _reject_unknown(params, ())
                host, port = self.server.server_address[:2]
                self._send_json(200, build_openapi(host, port))
            else:
                self._send_error(404, "not_found", "unknown endpoint")
        except _BadRequest as exc:
            self._send_error(400, exc.kind, str(exc))
        except _UpstreamError as exc:
            self._send_error(502, "upstream_error", str(exc))
        except Exception as exc:  # pragma: no cover - defensive
            self._send_error(
                500, "internal_error", f"{type(exc).__name__}: {exc}"
            )

    def _method_not_allowed(self) -> None:
        if not self._enforce_request_trust():
            return
        self._send_json(
            405,
            _error(
                "method_not_allowed",
                f"method {self.command} is not allowed; use GET",
            ),
            {"Allow": "GET"},
        )

    # Any non-GET verb gets a deterministic 405 (and no CORS preflight support).
    do_HEAD = _method_not_allowed  # noqa: N815
    do_POST = _method_not_allowed  # noqa: N815
    do_PUT = _method_not_allowed  # noqa: N815
    do_PATCH = _method_not_allowed  # noqa: N815
    do_DELETE = _method_not_allowed  # noqa: N815
    do_OPTIONS = _method_not_allowed  # noqa: N815

    # -- endpoint handlers ------------------------------------------------

    def _search_processes(self, params: Mapping[str, str]) -> None:
        _reject_unknown(params, _SEARCH_PARAMS)
        self._send_core(
            "search_processes",
            {
                "text": params.get("text", ""),
                "text_scope": params.get("text_scope", "any"),
                "entity": params.get("entity", ""),
                "nit": params.get("nit", ""),
                "department": params.get("department", ""),
                "municipality": params.get("municipality", ""),
                "unspsc": params.get("unspsc", ""),
                "unspsc_scope": params.get("unspsc_scope", "principal"),
                "modality": params.get("modality", ""),
                "status": params.get("status", ""),
                "min_value": params.get("min_value", ""),
                "max_value": params.get("max_value", ""),
                "view": _view_param(params),
                "since": params.get("since", ""),
                "until": params.get("until", ""),
                "limit": _int_param(params, "limit", 20, 1, MAX_LIMIT),
                "offset": _int_param(params, "offset", 0, 0, MAX_OFFSET),
            },
        )

    def _get_process(self, params: Mapping[str, str]) -> None:
        _reject_unknown(params, _PROCESS_PARAMS)
        reference = params.get("reference", "").strip()
        if not reference:
            raise _BadRequest("invalid_request", "'reference' is required")
        self._send_core(
            "get_process",
            {
                "reference": reference,
                "nit": params.get("nit", ""),
                "limit": _int_param(params, "limit", 30, 1, MAX_DETAIL_LIMIT),
            },
        )

    def _search_contracts(self, params: Mapping[str, str]) -> None:
        _reject_unknown(params, _CONTRACT_PARAMS)
        self._send_core(
            "search_contracts",
            {
                "process_id": params.get("process_id", ""),
                "contract_id": params.get("contract_id", ""),
                "entity": params.get("entity", ""),
                "nit": params.get("nit", ""),
                "department": params.get("department", ""),
                "municipality": params.get("municipality", ""),
                "unspsc": params.get("unspsc", ""),
                "modality": params.get("modality", ""),
                "status": params.get("status", ""),
                "min_value": params.get("min_value", ""),
                "max_value": params.get("max_value", ""),
                "view": _view_param(params),
                "limit": _int_param(params, "limit", 20, 1, MAX_LIMIT),
                "offset": _int_param(params, "offset", 0, 0, MAX_OFFSET),
            },
        )

    def _search_paa(self, params: Mapping[str, str]) -> None:
        _reject_unknown(params, _PAA_PARAMS)
        self._send_research(
            "search_paa",
            {
                "text": params.get("text", ""),
                "entity": params.get("entity", ""),
                "nit": params.get("nit", ""),
                "year": _optional_int_param(params, "year", 2000, 2100),
                "unspsc": params.get("unspsc", ""),
                "limit": _int_param(params, "limit", 20, 1, MAX_LIMIT),
                "offset": _int_param(params, "offset", 0, 0, MAX_OFFSET),
            },
        )

    def _get_contract_history(self, params: Mapping[str, str]) -> None:
        _reject_unknown(params, _HISTORY_PARAMS)
        contract_id = params.get("contract_id", "").strip()
        if not contract_id:
            raise _BadRequest("invalid_request", "'contract_id' is required")
        self._send_research(
            "get_contract_history",
            {
                "contract_id": contract_id,
                "limit": _int_param(
                    params, "limit", 10, 1, MAX_HISTORY_LIMIT
                ),
            },
            # A partial history payload (base source failed, complementary
            # sources still returned) is an upstream degradation, not a
            # client error; keep the body and report it as 502.
            partial_status=502,
        )

    def _send_core(self, function: str, kwargs: Mapping[str, Any]) -> None:
        try:
            core = _cli.get_core()
        except Exception as exc:
            raise _UpstreamError(f"core unavailable: {exc}") from exc

        try:
            result = getattr(core, function)(**kwargs)
        except ValueError as exc:
            raise _BadRequest("invalid_request", str(exc)) from exc
        except Exception as exc:
            if _cli.is_secop_error(exc, core):
                raise _UpstreamError(str(exc)) from exc
            raise

        if not isinstance(result, dict):
            result = {"data": result}
        self._send_json(200, result)

    def _send_research(
        self,
        function: str,
        kwargs: Mapping[str, Any],
        *,
        partial_status: int | None = None,
    ) -> None:
        try:
            research = _cli.get_research()
        except Exception as exc:
            raise _UpstreamError(f"research unavailable: {exc}") from exc

        try:
            result = getattr(research, function)(**kwargs)
        except ValueError as exc:
            raise _BadRequest("invalid_request", str(exc)) from exc
        except Exception as exc:
            if _research_upstream_error(exc, research):
                raise _UpstreamError(str(exc)) from exc
            raise

        if not isinstance(result, dict):
            result = {"data": result}
        if partial_status is not None and result.get("ok") is False:
            # Preserve the complementary sources and the original error body
            # instead of replacing it with the API's own error envelope.
            self._send_json(partial_status, result)
            return
        self._send_json(200, result)


class _SecopHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def create_server(host: str = DEFAULT_HOST, port: int = 0) -> ThreadingHTTPServer:
    """Create (but do not start) a loopback HTTP server.

    ``port=0`` asks the OS for an ephemeral port, which is useful for tests.
    """

    bound_host = _loopback_host(host)
    _validate_port(port, allow_zero=True)
    return _SecopHTTPServer((bound_host, port), SecopRequestHandler)


def serve(host: str = DEFAULT_HOST, port: int = DEFAULT_PORT) -> int:
    """Run the API until interrupted; returns a process exit code."""

    server = create_server(host, port)
    actual_host, actual_port = server.server_address[:2]
    print(
        f"Serving SECOP local API on http://{actual_host}:{actual_port}",
        file=sys.stderr,
        flush=True,
    )
    try:
        server.serve_forever(poll_interval=0.2)
    except KeyboardInterrupt:  # pragma: no cover - interactive
        return 0
    finally:
        server.server_close()
    return 0


def _port_arg(value: str) -> int:
    try:
        number = int(value, 10)
    except (TypeError, ValueError):
        raise argparse.ArgumentTypeError("port must be an integer") from None
    if not 1 <= number <= 65535:
        raise argparse.ArgumentTypeError("port must be between 1 and 65535")
    return number


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="secop-api",
        description=(
            "Local read-only HTTP API for SECOP Colombia. Binds to loopback only."
        ),
    )
    parser.add_argument("--host", default=DEFAULT_HOST)
    parser.add_argument("--port", type=_port_arg, default=DEFAULT_PORT)
    args = parser.parse_args(list(argv) if argv is not None else None)

    try:
        return serve(args.host, args.port)
    except ValueError as exc:
        print(f"secop-api: {exc}", file=sys.stderr, flush=True)
        return 2


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
