"""Read-only Python standard-library core for official SECOP Colombia data.

Scope and safety boundaries
---------------------------
* Public, read-only research against the official Socrata datasets published
  by Colombia Compra Eficiente on ``www.datos.gov.co``.
* No authenticated SECOP operations, no bid submission, no CAPTCHA automation.
* No legal, eligibility or "open now" conclusions are inferred. Status fields
  are copied exactly as published.
* All outbound requests are pinned to the official Socrata host. Redirects are
  refused, response bodies are bounded and result URLs are never dereferenced.
* A GET is retried at most once, only for transient failures (timeouts,
  connection failures, incomplete responses and HTTP 502/503/504), after a
  short deterministic pause. Validation, schema, size, redirect and HTTP 429
  responses are never retried.
* User input never becomes raw SoQL. Filter values are validated and quoted
  server-side; free text uses the Socrata ``$q`` parameter.

The module exposes four functions returning JSON-serialisable dictionaries:

``search_processes``, ``get_process``, ``search_contracts`` and ``sources``.

Invalid arguments raise :class:`ValueError`. Upstream/transport failures raise
:class:`SecopError`. A successful query with zero rows is *not* an error: it
returns ``ok=True`` with ``count=0`` and an explanatory note.
"""

from __future__ import annotations

import datetime as _dt
import decimal
import http.client
import json
import os
import re
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Iterable, Mapping, Sequence

__all__ = [
    "SecopError",
    "search_processes",
    "get_process",
    "search_contracts",
    "sources",
    "DATASETS",
    "OFFICIAL_LINKS",
    "SECOP_RESULT_HOSTS",
]

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

SOCRATA_HOST = "www.datos.gov.co"
SOCRATA_BASE = f"https://{SOCRATA_HOST}/resource"
ALLOWED_NETLOC = SOCRATA_HOST
HTTP_TIMEOUT_SECONDS = 20.0
# Bounded retry policy: one extra attempt after a fixed, deterministic pause
# (no jitter). The socket timeout applies per attempt; it is not a global
# wall-clock deadline for the whole request.
HTTP_RETRY_ATTEMPTS = 1
HTTP_RETRY_DELAY_SECONDS = 0.5
_RETRYABLE_HTTP_STATUSES = frozenset({502, 503, 504})
MAX_BODY_BYTES = 8 * 1024 * 1024
MAX_LIMIT = 100
MAX_DETAIL_LIMIT = 200
MAX_OFFSET = 1_000_000

_CC_LICENSE = "Creative Commons Attribution-ShareAlike 4.0 International (CC BY-SA 4.0)"
_CC_LICENSE_URL = "https://creativecommons.org/licenses/by-sa/4.0/"
_ATTRIBUTION = (
    "Agencia Nacional de Contratación Pública - Colombia Compra Eficiente"
)

# Result URLs are surfaced only when they are official SECOP portal links.
# Observed across the official datasets, urlproceso is HTTPS on this host.
SECOP_RESULT_HOSTS = frozenset({"community.secop.gov.co"})

# Verified official source catalogue. Only the two SECOP II datasets are
# queried by this core. SECOP I is listed as a verified reference only.
DATASETS: dict[str, dict[str, Any]] = {
    "processes": {
        "dataset_id": "p6dx-8zbt",
        "name": "SECOP II - Procesos de Contratación",
        "api_url": f"{SOCRATA_BASE}/p6dx-8zbt.json",
        "dataset_url": (
            "https://www.datos.gov.co/Estad-sticas-Nacionales/"
            "SECOP-II-Procesos-de-Contrataci-n/p6dx-8zbt"
        ),
        "attribution": _ATTRIBUTION,
        "license": _CC_LICENSE,
        "license_url": _CC_LICENSE_URL,
        "official_search_url": "https://www.colombiacompra.gov.co/secop/secop-ii",
        "portal_url": "https://community.secop.gov.co/",
        "query_lane": True,
    },
    "contracts": {
        "dataset_id": "jbjy-vk9h",
        "name": "SECOP II - Contratos Electrónicos",
        "api_url": f"{SOCRATA_BASE}/jbjy-vk9h.json",
        "dataset_url": (
            "https://www.datos.gov.co/Estad-sticas-Nacionales/"
            "SECOP-II-Contratos-Electr-nicos/jbjy-vk9h"
        ),
        "attribution": _ATTRIBUTION,
        "license": _CC_LICENSE,
        "license_url": _CC_LICENSE_URL,
        "official_search_url": "https://www.colombiacompra.gov.co/secop/secop-ii",
        "portal_url": "https://community.secop.gov.co/",
        "query_lane": True,
    },
    "secop_i_processes": {
        "dataset_id": "f789-7hwg",
        "name": "SECOP I - Procesos de Compra Pública",
        "api_url": f"{SOCRATA_BASE}/f789-7hwg.json",
        "dataset_url": (
            "https://www.datos.gov.co/Estad-sticas-Nacionales/"
            "SECOP-I-Procesos-de-Compra-P-blica/f789-7hwg"
        ),
        "attribution": _ATTRIBUTION,
        "license": _CC_LICENSE,
        "license_url": _CC_LICENSE_URL,
        "official_search_url": "https://www.colombiacompra.gov.co/secop/secop-i",
        "portal_url": "https://community.secop.gov.co/",
        "query_lane": False,
    },
}

OFFICIAL_LINKS: dict[str, str] = {
    "colombia_compra": "https://www.colombiacompra.gov.co/",
    "secop_ii": "https://www.colombiacompra.gov.co/secop/secop-ii",
    "secop_ii_manuals": "https://www.colombiacompra.gov.co/secop/secop-ii/manuales",
    "secop_i": "https://www.colombiacompra.gov.co/secop/secop-i",
    "normativa": "https://www.colombiacompra.gov.co/normativa",
    "secop_platform": "https://community.secop.gov.co/",
}

# Public fields deliberately surfaced by default. Full upstream rows are never
# returned. Supplier document numbers, legal-representative identifiers, bank
# details and personal document numbers are intentionally excluded.
_PROCESS_FIELDS: tuple[str, ...] = (
    "id_del_proceso",
    "id_del_portafolio",
    "referencia_del_proceso",
    "nombre_del_procedimiento",
    "descripci_n_del_procedimiento",
    "entidad",
    "nit_entidad",
    "departamento_entidad",
    "ciudad_entidad",
    "fase",
    "estado_del_procedimiento",
    "estado_resumen",
    "modalidad_de_contratacion",
    "tipo_de_contrato",
    "subtipo_de_contrato",
    "fecha_de_publicacion_del",
    "fecha_de_ultima_publicaci",
    "fecha_de_recepcion_de",
    "fecha_de_apertura_efectiva",
    "precio_base",
    "duracion",
    "unidad_de_duracion",
    "adjudicado",
    "fecha_adjudicacion",
    "valor_total_adjudicacion",
    "codigo_principal_de_categoria",
    "codigo_entidad",
)

_CONTRACT_FIELDS: tuple[str, ...] = (
    "nombre_entidad",
    "nit_entidad",
    "departamento",
    "ciudad",
    "sector",
    "rama",
    "entidad_centralizada",
    "proceso_de_compra",
    "id_contrato",
    "referencia_del_contrato",
    "estado_contrato",
    "codigo_de_categoria_principal",
    "descripcion_del_proceso",
    "objeto_del_contrato",
    "tipo_de_contrato",
    "modalidad_de_contratacion",
    "justificacion_modalidad_de",
    "fecha_de_firma",
    "fecha_de_inicio_del_contrato",
    "fecha_de_fin_del_contrato",
    "proveedor_adjudicado",
    "es_grupo",
    "es_pyme",
    "origen_de_los_recursos",
    "destino_gasto",
    "valor_del_contrato",
    "valor_facturado",
    "valor_pagado",
    "valor_pendiente_de_pago",
    "ultima_actualizacion",
    "codigo_entidad",
)

# Compact projections keep the public identifiers, phase/status, amount and
# critical timestamp fields needed to triage a row and follow its official
# link. They deliberately omit long descriptions and non-essential columns.
# ``urlproceso`` is appended to the upstream ``$select`` separately so that a
# rejected URL can never be echoed back by the normaliser.
_PROCESS_COMPACT_FIELDS: tuple[str, ...] = (
    "id_del_proceso",
    "id_del_portafolio",
    "referencia_del_proceso",
    "nombre_del_procedimiento",
    "entidad",
    "nit_entidad",
    "departamento_entidad",
    "ciudad_entidad",
    "fase",
    "estado_del_procedimiento",
    "estado_resumen",
    "modalidad_de_contratacion",
    "codigo_principal_de_categoria",
    "adjudicado",
    "precio_base",
    "valor_total_adjudicacion",
    "fecha_de_publicacion_del",
    "fecha_de_ultima_publicaci",
    "fecha_de_recepcion_de",
    "fecha_de_apertura_efectiva",
    "fecha_adjudicacion",
)

_CONTRACT_COMPACT_FIELDS: tuple[str, ...] = (
    "id_contrato",
    "proceso_de_compra",
    "referencia_del_contrato",
    "nombre_entidad",
    "nit_entidad",
    "departamento",
    "ciudad",
    "estado_contrato",
    "modalidad_de_contratacion",
    "tipo_de_contrato",
    "codigo_de_categoria_principal",
    "valor_del_contrato",
    "fecha_de_firma",
    "fecha_de_inicio_del_contrato",
    "fecha_de_fin_del_contrato",
    "ultima_actualizacion",
)

# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------


class SecopError(RuntimeError):
    """Raised when the upstream Socrata service fails or misbehaves."""

    def __init__(
        self,
        message: str,
        *,
        dataset_id: str | None = None,
        status: int | None = None,
        detail: Any = None,
    ) -> None:
        super().__init__(message)
        self.dataset_id = dataset_id
        self.status = status
        self.detail = detail

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": False,
            "error": "SecopError",
            "message": str(self),
            "dataset_id": self.dataset_id,
            "status": self.status,
            "detail": self.detail,
        }


# ---------------------------------------------------------------------------
# Validation helpers
# ---------------------------------------------------------------------------

_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_NIT_RE = re.compile(r"^(\d{1,15})(?:-(\d{1,2}))?$")
_DATE_ONLY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_NAIVE_DATETIME_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(:\d{2}(?:\.\d{1,6})?)?$"
)
_TZ_SUFFIX_RE = re.compile(r"(?:Z|[+-]\d{2}:?\d{2})$")
_REF_RE = re.compile(r"^[A-Za-z0-9ÁÉÍÓÚÜÑáéíóúüñ .,_/()#&+:-]{2,200}$")

_REQ_RE = re.compile(r"^CO1\.REQ\.\d+$")
_NTC_RE = re.compile(r"^CO1\.NTC\.\d+$")
_BDOS_RE = re.compile(r"^CO1\.BDOS\.\d+$")
_PCCNTR_RE = re.compile(r"^CO1\.PCCNTR\.\d+$")

# Reported numeric values are accepted only as plain non-negative ASCII
# decimal strings. Thousand separators, exponent notation, signs, non-ASCII
# digits and any other SoQL syntax are rejected before a numeric literal is
# built.
_MONEY_RE = re.compile(r"^[0-9]{1,18}(?:\.[0-9]{1,2})?$")
# Stored UNSPSC principal codes use the ``V1.<8 ASCII digits>`` form. The V1.
# prefix is optional in user input; the normalised value is always the 8
# digits.
_UNSPSC_RE = re.compile(r"^(?:V1\.)?([0-9]{8})$", re.IGNORECASE)
_VIEWS = frozenset({"full", "compact"})
_TEXT_SCOPES = frozenset({"any", "title"})
_UNSPSC_SCOPES = frozenset({"principal", "any"})


def _require_int(name: str, value: Any, low: int, high: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} must be an integer")
    if value < low or value > high:
        raise ValueError(f"{name} must be between {low} and {high}")
    return value


def _clean_text(
    name: str,
    value: Any,
    *,
    max_len: int,
    allow_empty: bool = True,
) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{name} must be a string")
    if _CONTROL_RE.search(value):
        raise ValueError(f"{name} contains unsupported control characters")
    cleaned = value.strip()
    if not cleaned and not allow_empty:
        raise ValueError(f"{name} must not be empty")
    if len(cleaned) > max_len:
        raise ValueError(f"{name} must be at most {max_len} characters")
    return cleaned


def _normalize_nit(value: Any) -> tuple[str, bool]:
    """Return (digits, check_digit_was_stripped)."""
    text = _clean_text("nit", value, max_len=20, allow_empty=True)
    if not text:
        return "", False
    match = _NIT_RE.fullmatch(text)
    if not match:
        raise ValueError(
            "nit must contain only digits with an optional check-digit suffix "
            "such as 890201222 or 890201222-1"
        )
    return match.group(1), match.group(2) is not None


def _normalize_view(value: Any) -> str:
    view = _clean_text("view", value, max_len=16)
    if view not in _VIEWS:
        raise ValueError("view must be 'full' or 'compact'")
    return view


def _normalize_unspsc(value: Any) -> str | None:
    """Return the canonical 8-digit UNSPSC principal code, if any."""
    text = _clean_text("unspsc", value, max_len=20)
    if not text:
        return None
    match = _UNSPSC_RE.fullmatch(text)
    if not match:
        raise ValueError(
            "unspsc must be an 8-digit UNSPSC principal code, optionally "
            "prefixed with V1. (for example 85171500 or V1.85171500)"
        )
    return match.group(1)


def _normalize_text_scope(value: Any) -> str:
    """Validate the free-text scope; ``any`` keeps the historical ``$q`` mode."""
    scope = _clean_text("text_scope", value, max_len=16)
    if scope not in _TEXT_SCOPES:
        raise ValueError("text_scope must be 'any' or 'title'")
    return scope


def _normalize_unspsc_scope(value: Any) -> str:
    """Validate whether UNSPSC matching includes additional categories."""
    scope = _clean_text("unspsc_scope", value, max_len=16)
    if scope not in _UNSPSC_SCOPES:
        raise ValueError("unspsc_scope must be 'principal' or 'any'")
    return scope


def _normalize_amount(name: str, value: Any) -> str | None:
    """Validate a reported numeric amount and return a canonical decimal string."""
    text = _clean_text(name, value, max_len=24)
    if not text:
        return None
    if not _MONEY_RE.fullmatch(text):
        raise ValueError(
            f"{name} must be a non-negative decimal amount without thousands "
            "separators or exponent notation (for example 235000000 or "
            "235000000.50)"
        )
    whole, separator, fraction = text.partition(".")
    canonical = str(int(whole))
    if separator:
        canonical += f".{fraction}"
    return canonical


def _equivalence_clause(field: str, value: str) -> str:
    """Build an exact-or-case-insensitive equality clause.

    ``lower()`` provides case-insensitive equivalence. The explicit exact
    comparison keeps accented values working even if the upstream engine's
    ``lower()`` implementation differs for a given character.
    """
    quoted = _soql_str(value)
    return f"({field} = {quoted} OR lower({field}) = lower({quoted}))"


def _projection_select(fields: Iterable[str]) -> str:
    """Return the upstream ``$select`` whitelist, including the result URL."""
    return ",".join(dict.fromkeys((*fields, "urlproceso")))


def _sanitize_contains(value: str) -> tuple[str, bool]:
    """Make a free-text value safe for a Socrata ``contains`` predicate.

    Socrata's ``contains`` treats ``%`` and ``_`` as SQL wildcards. They are
    replaced with spaces so that user input cannot broaden the query.
    """
    cleaned = re.sub(r"\s+", " ", value.replace("%", " ").replace("_", " ")).strip()
    return cleaned, cleaned != value.strip()


def _exact_category_token_clauses(field: str, token: str) -> list[str]:
    """Return server-side clauses that match ``token`` as an exact list item.

    Socrata exposes ``starts_with``, ``contains`` and ``LIKE`` but not
    ``ends_with`` or regular expressions. A live probe of ``p6dx-8zbt``
    confirmed that ``categorias_adicionales`` stores ``V1<8 digits>`` tokens
    separated by ``", "`` (for example ``V180111700, V180161500``) and that
    all four positions below partition the exact matches. Requiring the
    delimiters means a code cannot be found as a fragment of a longer token,
    and because the filter is server-side pagination stays honest.
    """
    quoted = _soql_str(token)
    return [
        f"{field} = {quoted}",
        f"starts_with({field}, {_soql_str(token + ',')})",
        f"contains({field}, {_soql_str(', ' + token + ',')})",
        f"{field} LIKE {_soql_str('%, ' + token)}",
    ]


def _unspsc_any_clauses(code: str) -> list[str]:
    """Match principal or additional categories, exact-token only.

    The principal column uses the dotted ``V1.<code>`` form. Additional
    categories are published concatenated as ``V1<code>``; the dotted variant
    is included defensively so either published encoding is matched exactly.
    """
    clauses = [
        f"codigo_principal_de_categoria = {_soql_str(f'V1.{code}')}",
    ]
    for token in (f"V1{code}", f"V1.{code}"):
        clauses.extend(
            _exact_category_token_clauses("categorias_adicionales", token)
        )
    return clauses


def _normalize_bound(value: Any, name: str, *, end_of_day: bool) -> str | None:
    """Validate and normalise a naive date/datetime filter bound.

    No timezone conversion is performed. Timezone-aware values are rejected
    instead of being silently reinterpreted.
    """
    text = _clean_text(name, value, max_len=40, allow_empty=True)
    if not text:
        return None
    if _TZ_SUFFIX_RE.search(text):
        raise ValueError(
            f"{name} must be a naive date or datetime without a timezone "
            "offset; SECOP timestamps are not reinterpreted"
        )
    if _DATE_ONLY_RE.fullmatch(text):
        parsed = _dt.date.fromisoformat(text)
        base = parsed.isoformat()
        # SECOP floating timestamps carry milliseconds. Ending at
        # 23:59:59.999 includes rows in the final second instead of
        # excluding values such as 23:59:59.500.
        return base + ("T23:59:59.999" if end_of_day else "T00:00:00")
    if _NAIVE_DATETIME_RE.fullmatch(text):
        normalized = text.replace(" ", "T")
        _dt.datetime.fromisoformat(normalized)  # raises ValueError if invalid
        return normalized
    raise ValueError(
        f"{name} must be YYYY-MM-DD or a naive ISO datetime such as "
        "YYYY-MM-DDTHH:MM:SS"
    )


def _soql_str(value: str) -> str:
    """Quote a validated value for SoQL, doubling single quotes."""
    return "'" + value.replace("'", "''") + "'"


def _utc_now() -> str:
    return (
        _dt.datetime.now(_dt.timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )


def _dataset_source(key: str) -> dict[str, Any]:
    meta = DATASETS[key]
    return {
        "dataset_id": meta["dataset_id"],
        "name": meta["name"],
        "api_url": meta["api_url"],
        "dataset_url": meta["dataset_url"],
        "attribution": meta["attribution"],
        "license": meta["license"],
        "license_url": meta["license_url"],
        "official_search_url": meta["official_search_url"],
        "portal_url": meta["portal_url"],
    }


# ---------------------------------------------------------------------------
# HTTP layer
# ---------------------------------------------------------------------------


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Refuse every redirect so the official host and app token stay pinned."""

    def redirect_request(
        self,
        req: urllib.request.Request,
        fp: Any,
        code: int,
        msg: str,
        headers: Mapping[str, str],
        newurl: str,
    ) -> None:
        raise SecopError(
            "Refusing HTTP redirect from the official Socrata endpoint",
            status=code,
            detail={"redirect_target": newurl},
        )


_OPENER = urllib.request.build_opener(_NoRedirect())


def _verify_final_url(url: str) -> None:
    parts = urllib.parse.urlsplit(url)
    if parts.scheme != "https" or parts.netloc != ALLOWED_NETLOC:
        raise SecopError(
            "Upstream response left the whitelisted Socrata host",
            detail={"final_url": url},
        )


def _validate_rows(
    rows: Any,
    *,
    dataset_id: str,
    required_identifier: str | None = None,
) -> None:
    """Reject malformed upstream rows instead of returning a false success.

    A successful Socrata response must be a list of JSON objects. When
    ``required_identifier`` is supplied, every row must also carry the
    dataset's primary identifier used by this core. This guards against schema
    changes, proxy error pages encoded as JSON and empty-looking rows that
    would otherwise be normalised into meaningless items.
    """
    if not isinstance(rows, list):
        raise SecopError(
            f"Upstream payload for {dataset_id} is not a JSON array",
            dataset_id=dataset_id,
            detail={"type": type(rows).__name__},
        )
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise SecopError(
                f"Upstream row {index} for {dataset_id} is not a JSON object",
                dataset_id=dataset_id,
                detail={"index": index, "type": type(row).__name__},
            )
        if required_identifier is None:
            continue
        value = row.get(required_identifier)
        if value is None or (isinstance(value, str) and not value.strip()):
            raise SecopError(
                f"Upstream row {index} for {dataset_id} is missing the required "
                f"identifier '{required_identifier}'",
                dataset_id=dataset_id,
                detail={
                    "index": index,
                    "required_identifier": required_identifier,
                    "row_keys": sorted(str(k) for k in row.keys()),
                },
            )


def _read_http_error(exc: urllib.error.HTTPError) -> Any:
    try:
        raw = exc.read(64 * 1024)
    except Exception:  # pragma: no cover - defensive
        raw = None
    finally:
        try:
            exc.close()
        except Exception:  # pragma: no cover - defensive
            pass
    if not raw:
        return None
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return raw.decode("utf-8", errors="replace")[:2000]


def _retry_pause(seconds: float) -> None:
    """Pause before the single bounded retry of a transient GET failure.

    This module-level seam keeps the delay deterministic (no jitter, no
    randomness) and lets tests replace the sleep without waiting.
    """
    time.sleep(seconds)


class _RetryableFailure(SecopError):
    """Internal marker for a transient failure eligible for one more attempt.

    It never escapes :func:`_http_get`; an exhausted retry budget is re-raised
    as a plain :class:`SecopError` so the public error contract is unchanged.
    """


_PERMANENT_URL_REASONS = (ssl.SSLError, ssl.CertificateError)


def _is_retryable_url_error(reason: Any) -> bool:
    """Return whether a ``URLError.reason`` describes a transient condition.

    TLS handshake and certificate verification failures are trust or
    configuration problems: repeating the same request cannot fix them, so
    they are permanent. Timeouts, resets, refused connections and DNS blips
    are treated as transient and receive the single bounded retry.
    """
    return not isinstance(reason, _PERMANENT_URL_REASONS)


def _http_get_once(
    dataset_id: str,
    params: Sequence[tuple[str, str]],
    *,
    required_identifier: str | None = None,
) -> tuple[list[dict[str, Any]], int, str]:
    """Perform exactly one GET attempt and normalise its outcome."""
    query = urllib.parse.urlencode(list(params))
    url = f"{SOCRATA_BASE}/{dataset_id}.json?{query}"
    request = urllib.request.Request(url, method="GET")
    request.add_header("Accept", "application/json")
    request.add_header(
        "User-Agent", "secop-colombia-core/1.0 (public read-only research)"
    )
    token = os.environ.get("SECOP_SOCRATA_APP_TOKEN")
    if token:
        request.add_header("X-App-Token", token)

    try:
        with _OPENER.open(request, timeout=HTTP_TIMEOUT_SECONDS) as response:
            _verify_final_url(response.geturl())
            body = response.read(MAX_BODY_BYTES + 1)
            status = int(getattr(response, "status", 200))
            final_url = response.geturl()
    except SecopError:
        # Includes redirect refusals and final-host violations: permanent.
        raise
    except urllib.error.HTTPError as exc:
        detail = _read_http_error(exc)
        message = f"Upstream HTTP {exc.code} for dataset {dataset_id}"
        if isinstance(detail, dict):
            upstream_message = detail.get("message") or detail.get("error")
            if upstream_message:
                message = f"{message}: {upstream_message}"
        retryable = exc.code in _RETRYABLE_HTTP_STATUSES
        if exc.code == 429:
            # Rate limiting is never retried automatically: the caller must
            # wait for the limit window to reset.
            message = (
                f"{message} (rate limited; wait before querying again instead "
                "of retrying immediately)"
            )
        error_type = _RetryableFailure if retryable else SecopError
        raise error_type(
            message,
            dataset_id=dataset_id,
            status=exc.code,
            detail=detail,
        ) from None
    except urllib.error.URLError as exc:
        if not _is_retryable_url_error(exc.reason):
            raise SecopError(
                f"Permanent connection failure while querying {dataset_id}",
                dataset_id=dataset_id,
                detail=str(exc.reason),
            ) from None
        raise _RetryableFailure(
            f"Could not reach the official Socrata endpoint for {dataset_id}",
            dataset_id=dataset_id,
            detail=str(exc.reason),
        ) from None
    except ssl.SSLError as exc:
        raise SecopError(
            f"TLS failure while querying {dataset_id}",
            dataset_id=dataset_id,
            detail=str(exc),
        ) from None
    except http.client.HTTPException as exc:
        # RemoteDisconnected also subclasses ConnectionResetError/OSError, so
        # this branch must precede the generic OSError one.
        raise _RetryableFailure(
            f"Incomplete HTTP response while querying {dataset_id}",
            dataset_id=dataset_id,
            detail=repr(exc),
        ) from None
    except (TimeoutError, OSError) as exc:
        raise _RetryableFailure(
            f"Network failure while querying {dataset_id}",
            dataset_id=dataset_id,
            detail=str(exc),
        ) from None

    if len(body) > MAX_BODY_BYTES:
        raise SecopError(
            f"Upstream response for {dataset_id} exceeded the "
            f"{MAX_BODY_BYTES}-byte safety cap",
            dataset_id=dataset_id,
        )
    try:
        payload = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SecopError(
            f"Upstream returned invalid JSON for {dataset_id}",
            dataset_id=dataset_id,
            detail=str(exc),
        ) from None

    if isinstance(payload, dict):
        message = payload.get("message") or payload.get("error")
        raise SecopError(
            message or f"Unexpected JSON object response for {dataset_id}",
            dataset_id=dataset_id,
            detail=payload,
        )
    if not isinstance(payload, list):
        raise SecopError(
            f"Unexpected JSON shape for {dataset_id}: {type(payload).__name__}",
            dataset_id=dataset_id,
        )
    if required_identifier is not None:
        _validate_rows(
            payload,
            dataset_id=dataset_id,
            required_identifier=required_identifier,
        )
    else:
        _validate_rows(payload, dataset_id=dataset_id)
    return payload, status, final_url


def _http_get(
    dataset_id: str,
    params: Sequence[tuple[str, str]],
    *,
    required_identifier: str | None = None,
) -> tuple[list[dict[str, Any]], int, str]:
    """Fetch a Socrata resource with at most one transient-failure retry.

    The response body is capped at :data:`MAX_BODY_BYTES`. Empty arrays are a
    successful result. Non-list JSON, Socrata error envelopes and transport
    failures raise :class:`SecopError`.

    Only timeouts, connection failures, incomplete HTTP responses and HTTP
    502/503/504 are retried, once, after :data:`HTTP_RETRY_DELAY_SECONDS`.
    Filter validation happens before any request; schema, size, redirect,
    JSON-shape and ``429`` responses are permanent and never retried. Each
    attempt keeps the bounded :data:`HTTP_TIMEOUT_SECONDS` socket timeout,
    which is per attempt and not a global wall-clock deadline.
    """
    attempts = 1 + HTTP_RETRY_ATTEMPTS
    last_failure: _RetryableFailure | None = None
    for attempt in range(attempts):
        try:
            return _http_get_once(
                dataset_id,
                params,
                required_identifier=required_identifier,
            )
        except _RetryableFailure as exc:
            last_failure = exc
            if attempt + 1 < attempts:
                _retry_pause(HTTP_RETRY_DELAY_SECONDS)
    if last_failure is None:  # pragma: no cover - defensive
        raise SecopError(
            f"Could not query the official Socrata endpoint for {dataset_id}",
            dataset_id=dataset_id,
        )
    raise SecopError(
        str(last_failure),
        dataset_id=last_failure.dataset_id,
        status=last_failure.status,
        detail=last_failure.detail,
    ) from None


# ---------------------------------------------------------------------------
# Normalisation and response assembly
# ---------------------------------------------------------------------------


def _safe_result_url(value: Any) -> tuple[str | None, bool]:
    """Return ``(url, rejected)`` for a ``urlproceso`` value.

    Only HTTPS URLs on an exact allowlisted official SECOP host are surfaced.
    Malformed URLs, userinfo-bearing URLs, other hosts, other schemes and
    non-default ports are rejected. The URL is never fetched.
    """
    if isinstance(value, dict):
        value = value.get("url")
    if not isinstance(value, str):
        return None, False
    text = value.strip()
    if not text:
        return None, False
    if _CONTROL_RE.search(text) or any(ch.isspace() for ch in text):
        return None, True
    try:
        parts = urllib.parse.urlsplit(text)
        port = parts.port
    except ValueError:
        return None, True
    if parts.scheme.lower() != "https":
        return None, True
    host = (parts.hostname or "").lower()
    if host not in SECOP_RESULT_HOSTS:
        return None, True
    if parts.username is not None or parts.password is not None:
        return None, True
    if port not in (None, 443):
        return None, True
    return text, False


def _normalize_row(
    row: Mapping[str, Any], fields: Iterable[str]
) -> tuple[dict[str, Any], bool]:
    item = {field: row[field] for field in fields if field in row and row[field] is not None}
    url, rejected = _safe_result_url(row.get("urlproceso"))
    if url:
        item["urlproceso"] = url
    return item, rejected


def _normalize_rows(
    rows: Sequence[Mapping[str, Any]], fields: Iterable[str]
) -> tuple[list[dict[str, Any]], int]:
    items: list[dict[str, Any]] = []
    rejected = 0
    for row in rows:
        item, was_rejected = _normalize_row(row, fields)
        items.append(item)
        rejected += int(was_rejected)
    return items, rejected


def _row_notice_uid(row: Mapping[str, Any]) -> str | None:
    """Return the exact ``noticeUID`` encoded in a row's official URL, if any."""
    url = row.get("urlproceso")
    if isinstance(url, dict):
        url = url.get("url")
    if not isinstance(url, str):
        return None
    query = urllib.parse.urlsplit(url).query
    values = urllib.parse.parse_qs(query).get("noticeUID") or []
    if not values:
        return None
    value = values[0].strip()
    return value.upper() if value else None


def _paginate(
    rows: list[dict[str, Any]],
    *,
    limit: int,
    offset: int,
    item_key: str,
) -> tuple[list[dict[str, Any]], bool, int | None]:
    """Trim the ``limit + 1`` probe row and report truncation explicitly."""
    has_more = len(rows) > limit
    visible = rows[:limit]
    next_offset = offset + len(visible) if has_more else None
    return visible, has_more, next_offset


def _base_envelope(
    *,
    dataset_key: str,
    limit: int,
    offset: int,
    returned: int,
    has_more: bool,
    next_offset: int | None,
    filters: Mapping[str, Any],
    order: str,
) -> dict[str, Any]:
    meta = DATASETS[dataset_key]
    return {
        "dataset_id": meta["dataset_id"],
        "limit": limit,
        "offset": offset,
        "returned": returned,
        "has_more": has_more,
        "next_offset": next_offset,
        "truncated": has_more,
        "filters": dict(filters),
        "order": order,
    }


def _response(
    *,
    kind: str,
    dataset_key: str,
    query: Mapping[str, Any],
    items: list[dict[str, Any]],
    envelope: Mapping[str, Any],
    notes: list[str],
) -> dict[str, Any]:
    return {
        "ok": True,
        "kind": kind,
        "dataset_id": DATASETS[dataset_key]["dataset_id"],
        "dataset_name": DATASETS[dataset_key]["name"],
        "source": _dataset_source(dataset_key),
        "retrieved_at": _utc_now(),
        "query": dict(query),
        "count": len(items),
        "items": items,
        "envelope": dict(envelope),
        "notes": notes,
    }


def _common_notes(
    *,
    dataset_key: str,
    items: list[dict[str, Any]],
    has_more: bool,
    next_offset: int | None,
    privacy: str,
    status_note: str | None = None,
) -> list[str]:
    meta = DATASETS[dataset_key]
    notes = [
        f"Read-only public query against the official dataset {meta['dataset_id']} "
        f"({meta['name']}) on www.datos.gov.co.",
        status_note
        or (
            "Status fields are copied exactly as published; they are not a "
            "real-time open/closed determination and may lag the SECOP II portal."
        ),
        privacy,
    ]
    if not items:
        notes.append(
            "Zero rows were returned. This is an empty result, not an upstream "
            "failure; verify the identifiers or broaden the filters."
        )
    if has_more:
        notes.append(
            f"Results were truncated to the page size. More rows may exist; "
            f"continue with offset={next_offset}."
        )
    else:
        notes.append(
            "The limit+1 probe returned no extra row, so this page is not "
            "indicating further results."
        )
    return notes


def _process_privacy_note() -> str:
    return (
        "Supplier and individual personal document identifiers are intentionally "
        "omitted. The official record link is preserved in urlproceso and is never "
        "dereferenced by this core."
    )


def _rejected_url_note(count: int) -> str:
    hosts = ", ".join(sorted(SECOP_RESULT_HOSTS))
    return (
        f"Omitted {count} result URL(s) whose urlproceso was not HTTPS on an "
        f"allowlisted official SECOP host ({hosts}); malformed, userinfo-bearing "
        "and non-official URLs are never surfaced or dereferenced."
    )


def _contract_privacy_note() -> str:
    return (
        "Supplier document numbers, legal-representative identifiers, bank "
        "details and personal document numbers are intentionally omitted. The "
        "official record link is preserved in urlproceso and is never "
        "dereferenced by this core."
    )


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def search_processes(
    *,
    text: str = "",
    text_scope: str = "any",
    entity: str = "",
    nit: str = "",
    department: str = "",
    municipality: str = "",
    unspsc: str = "",
    unspsc_scope: str = "principal",
    modality: str = "",
    status: str = "",
    min_value: str = "",
    max_value: str = "",
    view: str = "full",
    since: str = "",
    until: str = "",
    limit: int = 20,
    offset: int = 0,
) -> dict[str, Any]:
    """Search SECOP II contracting processes (dataset ``p6dx-8zbt``)."""
    limit = _require_int("limit", limit, 1, MAX_LIMIT)
    offset = _require_int("offset", offset, 0, MAX_OFFSET)
    text = _clean_text("text", text, max_len=200)
    text_scope = _normalize_text_scope(text_scope)
    if text_scope != "any" and not text:
        raise ValueError("text is required when text_scope is 'title'")
    entity = _clean_text("entity", entity, max_len=200)
    department = _clean_text("department", department, max_len=120)
    municipality = _clean_text("municipality", municipality, max_len=120)
    modality = _clean_text("modality", modality, max_len=160)
    status = _clean_text("status", status, max_len=160)
    view = _normalize_view(view)
    unspsc_code = _normalize_unspsc(unspsc)
    unspsc_scope = _normalize_unspsc_scope(unspsc_scope)
    if unspsc_scope != "principal" and not unspsc_code:
        raise ValueError("unspsc is required when unspsc_scope is 'any'")
    min_value_norm = _normalize_amount("min_value", min_value)
    max_value_norm = _normalize_amount("max_value", max_value)
    if (
        min_value_norm
        and max_value_norm
        and decimal.Decimal(min_value_norm) > decimal.Decimal(max_value_norm)
    ):
        raise ValueError("min_value must be lower than or equal to max_value")
    nit_value, nit_stripped = _normalize_nit(nit)
    since_norm = _normalize_bound(since, "since", end_of_day=False)
    until_norm = _normalize_bound(until, "until", end_of_day=True)
    if since_norm and until_norm and since_norm > until_norm:
        raise ValueError("since must be earlier than or equal to until")

    notes: list[str] = []
    clauses: list[str] = []
    filters: dict[str, Any] = {}

    if nit_value:
        clauses.append(f"nit_entidad = {_soql_str(nit_value)}")
        filters["nit"] = nit_value
        if nit_stripped:
            notes.append("The NIT check-digit suffix was ignored for dataset matching.")
    if department:
        clauses.append(f"departamento_entidad = {_soql_str(department)}")
        filters["department"] = department
    if municipality:
        clauses.append(_equivalence_clause("ciudad_entidad", municipality))
        filters["municipality"] = municipality
    if text and text_scope == "title":
        title_text, title_changed = _sanitize_contains(text)
        if not title_text:
            raise ValueError(
                "text must contain at least one non-wildcard character when "
                "text_scope is 'title'"
            )
        clauses.append(
            "contains(lower(nombre_del_procedimiento), "
            f"{_soql_str(title_text.lower())})"
        )
        filters["text"] = text
        filters["text_scope"] = text_scope
        if title_changed:
            notes.append(
                "The title filter contained SQL wildcard characters (% or _); "
                "they were treated as spaces to keep the query literal."
            )
    if unspsc_code:
        if unspsc_scope == "any":
            clauses.append("(" + " OR ".join(_unspsc_any_clauses(unspsc_code)) + ")")
            filters["unspsc_scope"] = unspsc_scope
        else:
            clauses.append(
                "codigo_principal_de_categoria = "
                f"{_soql_str(f'V1.{unspsc_code}')}"
            )
        filters["unspsc"] = unspsc_code
    if modality:
        clauses.append(_equivalence_clause("modalidad_de_contratacion", modality))
        filters["modality"] = modality
    if status:
        clauses.append(_equivalence_clause("estado_del_procedimiento", status))
        filters["status"] = status
    if min_value_norm:
        clauses.append(f"precio_base >= {min_value_norm}")
        filters["min_value"] = min_value_norm
    if max_value_norm:
        clauses.append(f"precio_base <= {max_value_norm}")
        filters["max_value"] = max_value_norm
    if entity:
        entity_safe, changed = _sanitize_contains(entity)
        filters["entity"] = entity
        if entity_safe:
            clauses.append(f"contains(lower(entidad), {_soql_str(entity_safe.lower())})")
            if changed:
                notes.append(
                    "The entity filter contained SQL wildcard characters (% or _); "
                    "they were treated as spaces to keep the query literal."
                )
        else:
            notes.append("The entity filter was empty after sanitisation and was ignored.")
    if since_norm:
        clauses.append(f"fecha_de_publicacion_del >= {_soql_str(since_norm)}")
        filters["since"] = since_norm
    if until_norm:
        clauses.append(f"fecha_de_publicacion_del <= {_soql_str(until_norm)}")
        filters["until"] = until_norm

    fields = list(_PROCESS_COMPACT_FIELDS if view == "compact" else _PROCESS_FIELDS)
    if unspsc_scope == "any":
        fields.append("categorias_adicionales")
    params: list[tuple[str, str]] = []
    if text and text_scope == "any":
        # Historical/default behaviour: the caller's text is sent unchanged as
        # Socrata's full-text ``$q`` parameter.
        params.append(("$q", text))
        filters["text"] = text
        filters["text_scope"] = text_scope
    if clauses:
        params.append(("$where", " AND ".join(clauses)))
    params.append(("$select", _projection_select(fields)))
    params.append(("$limit", str(limit + 1)))
    params.append(("$offset", str(offset)))
    params.append(("$order", "fecha_de_publicacion_del DESC, :id"))

    rows, _status, _final_url = _http_get(
        DATASETS["processes"]["dataset_id"],
        params,
        required_identifier="id_del_proceso",
    )
    _validate_rows(
        rows,
        dataset_id=DATASETS["processes"]["dataset_id"],
        required_identifier="id_del_proceso",
    )
    items_raw, has_more, next_offset = _paginate(
        rows, limit=limit, offset=offset, item_key="id_del_proceso"
    )
    items, rejected_urls = _normalize_rows(items_raw, fields)
    if rejected_urls:
        notes.append(_rejected_url_note(rejected_urls))

    if municipality or modality or status:
        notes.append(
            "Structured text filters use exact or case-insensitive equality on "
            "the published value; they are not substring searches."
        )
    if unspsc_code:
        if unspsc_scope == "any":
            notes.append(
                "The UNSPSC filter matches the exact principal category and "
                "exact additional-category tokens (V1<code> or V1.<code>); "
                "codes embedded in longer tokens are not matched."
            )
        else:
            notes.append(
                f"The UNSPSC filter matches only the principal category code "
                f"V1.{unspsc_code}; codes listed under additional categories are "
                "not included."
            )
    if min_value_norm or max_value_norm:
        notes.append(
            "Value filters compare the reported numeric field precio_base "
            "using plain decimal bounds without thousands separators or "
            "exponent notation. The dataset does not establish currency or "
            "unit semantics, so confirm the amount in the official record."
        )
    if view == "compact":
        notes.append(
            "The compact view requests only identifiers, phase/status, amount, "
            "critical timestamps and the official link; the full view remains "
            "the default."
        )
    if text:
        if text_scope == "title":
            notes.append(
                "The title filter is a case-insensitive substring search on "
                "nombre_del_procedimiento only; Socrata $q is not used."
            )
        else:
            notes.append(
                "The text filter uses Socrata full-text search ($q) and may match "
                "descriptions and identifiers, not only titles."
            )
    if since_norm or until_norm:
        notes.append(
            "Date filters use fecha_de_publicacion_del as floating timestamps; no "
            "timezone conversion is applied. Date-only since starts at 00:00:00 "
            "and date-only until ends at 23:59:59.999, so the final "
            "millisecond-resolution second is included."
        )
    notes.extend(
        _common_notes(
            dataset_key="processes",
            items=items,
            has_more=has_more,
            next_offset=next_offset,
            privacy=_process_privacy_note(),
        )
    )

    envelope = _base_envelope(
        dataset_key="processes",
        limit=limit,
        offset=offset,
        returned=len(items),
        has_more=has_more,
        next_offset=next_offset,
        filters=filters,
        order="fecha_de_publicacion_del DESC, :id",
    )
    envelope["view"] = view
    query = {
        "text": text,
        "text_scope": text_scope,
        "entity": entity,
        "nit": nit_value,
        "department": department,
        "municipality": municipality,
        "unspsc": unspsc_code or "",
        "unspsc_scope": unspsc_scope,
        "modality": modality,
        "status": status,
        "min_value": min_value_norm or "",
        "max_value": max_value_norm or "",
        "view": view,
        "since": since_norm or "",
        "until": until_norm or "",
        "limit": limit,
        "offset": offset,
    }
    return _response(
        kind="process_search",
        dataset_key="processes",
        query=query,
        items=items,
        envelope=envelope,
        notes=notes,
    )


def get_process(
    reference: str,
    *,
    nit: str = "",
    limit: int = 30,
) -> dict[str, Any]:
    """Fetch every matching phase for an exact SECOP II process reference.

    Accepted reference forms:

    * ``CO1.REQ.<digits>`` -> ``id_del_proceso`` exact match.
    * ``CO1.NTC.<digits>`` -> official ``urlproceso`` notice UID match.
    * ``CO1.BDOS.<digits>`` -> ``id_del_portafolio`` exact match.
    * Any other process reference -> exact ``referencia_del_proceso`` match,
      plus optional ``<reference> (<phase>)`` suffix variants.

    ``CO1.PCCNTR.*`` contract identifiers are rejected here; use
    :func:`search_contracts`.
    """
    limit = _require_int("limit", limit, 1, MAX_DETAIL_LIMIT)
    reference = _clean_text("reference", reference, max_len=200, allow_empty=False)
    if not _REF_RE.fullmatch(reference):
        raise ValueError(
            "reference contains unsupported characters; use the official "
            "reference, CO1.REQ..., CO1.NTC... or CO1.BDOS... identifier"
        )
    nit_value, nit_stripped = _normalize_nit(nit)

    notes: list[str] = [
        "Exact process lookup by official identifier.",
        "All matching phases (up to the page limit) are returned; no single "
        "'latest' phase is inferred. Confirm phase order on the official portal.",
        _process_privacy_note(),
        "Status fields are copied exactly as published and are not a real-time "
        "open/closed determination.",
    ]
    if nit_stripped:
        notes.append("The NIT check-digit suffix was ignored for dataset matching.")

    upper = reference.upper()
    base_reference = reference
    variant = "reference"
    filters: dict[str, Any] = {"reference": reference}
    clauses: list[str] = []

    if _PCCNTR_RE.fullmatch(upper):
        raise ValueError(
            "CO1.PCCNTR.* is a SECOP II contract identifier; use "
            "search_contracts(contract_id=...) instead"
        )
    elif _REQ_RE.fullmatch(upper):
        variant = "id_del_proceso"
        clauses.append(f"id_del_proceso = {_soql_str(upper)}")
        filters["id_del_proceso"] = upper
        notes.append("Reference resolved as an internal SECOP II process id (CO1.REQ).")
    elif _NTC_RE.fullmatch(upper):
        variant = "notice_uid"
        canonical = (
            "https://community.secop.gov.co/Public/Tendering/OpportunityDetail/"
            f"Index?noticeUID={upper}"
        )
        # Exact equality plus a separator-bounded suffix match. A bare
        # ``canonical + '%'`` would also accept a longer numeric UID sharing the
        # prefix (for example CO1.NTC.113108850 versus CO1.NTC.11310885).
        clauses.append(
            "("
            f"urlproceso = {_soql_str(canonical)}"
            f" OR urlproceso.url = {_soql_str(canonical)}"
            f" OR urlproceso.url like {_soql_str(canonical + '&%')}"
            ")"
        )
        filters["notice_uid"] = upper
        notes.append(
            "Notice UID lookup matches the exact urlproceso noticeUID, or a "
            "separator-bounded suffix such as '&isFromPublicArea=...'. Longer "
            "numeric UIDs sharing a prefix are not accepted."
        )
        notes.append(
            "The SECOP II export may omit internal phase notice UIDs; a zero "
            "result is not proof that the notice does not exist on the portal."
        )
    elif _BDOS_RE.fullmatch(upper):
        variant = "id_del_portafolio"
        clauses.append(f"id_del_portafolio = {_soql_str(upper)}")
        filters["id_del_portafolio"] = upper
        notes.append("Reference resolved as a SECOP II portfolio id (CO1.BDOS).")
    else:
        base_reference = reference.split(" (", 1)[0].strip()
        clauses.append(f"referencia_del_proceso = {_soql_str(base_reference)}")
        filters["referencia_del_proceso"] = base_reference
        if base_reference != reference:
            notes.append(
                f"Reference was normalised to the base reference "
                f"'{base_reference}' for optional phase-suffix matching."
            )
        if "_" not in base_reference:
            clauses.append(
                f"referencia_del_proceso like {_soql_str(base_reference + ' (%')}"
            )
        else:
            notes.append(
                "The reference contains an underscore, so only the exact "
                "reference was matched to avoid SQL wildcard ambiguity."
            )

    if nit_value:
        clauses.append(f"nit_entidad = {_soql_str(nit_value)}")
        filters["nit"] = nit_value

    if variant == "reference":
        reference_clauses = [
            clause for clause in clauses if "referencia_del_proceso" in clause
        ]
        where = " OR ".join(reference_clauses)
        if len(reference_clauses) > 1:
            where = f"({where})"
        if nit_value:
            where += f" AND nit_entidad = {_soql_str(nit_value)}"
    else:
        where = " AND ".join(clauses)

    params: list[tuple[str, str]] = [
        ("$where", where),
        ("$limit", str(limit + 1)),
        ("$order", "fecha_de_ultima_publicaci DESC, :id"),
    ]

    rows, _status, _final_url = _http_get(
        DATASETS["processes"]["dataset_id"],
        params,
        required_identifier="id_del_proceso",
    )
    _validate_rows(
        rows,
        dataset_id=DATASETS["processes"]["dataset_id"],
        required_identifier="id_del_proceso",
    )
    if variant == "notice_uid":
        before_filter = len(rows)
        rows = [row for row in rows if _row_notice_uid(row) == upper]
        dropped = before_filter - len(rows)
        if dropped:
            notes.append(
                f"Discarded {dropped} upstream row(s) whose noticeUID did not "
                f"match '{upper}' exactly; no prefix collision is accepted."
            )
    items_raw, has_more, next_offset = _paginate(
        rows, limit=limit, offset=0, item_key="id_del_proceso"
    )
    items, rejected_urls = _normalize_rows(items_raw, _PROCESS_FIELDS)
    if rejected_urls:
        notes.append(_rejected_url_note(rejected_urls))

    if has_more:
        notes.append(
            f"Only the first {limit} matching phases are shown; increase limit "
            f"(max {MAX_DETAIL_LIMIT}) or refine the reference."
        )
    if not items:
        notes.append(
            "No matching phase was found in the SECOP II export. Check the "
            "identifier, NIT filter or official portal link."
        )

    envelope = _base_envelope(
        dataset_key="processes",
        limit=limit,
        offset=0,
        returned=len(items),
        has_more=has_more,
        next_offset=next_offset,
        filters=filters,
        order="fecha_de_ultima_publicaci DESC, :id",
    )
    query = {
        "reference": reference,
        "variant": variant,
        "base_reference": base_reference,
        "nit": nit_value,
        "limit": limit,
    }
    return _response(
        kind="process_detail",
        dataset_key="processes",
        query=query,
        items=items,
        envelope=envelope,
        notes=notes,
    )


def search_contracts(
    *,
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
    """Search SECOP II electronic contracts (dataset ``jbjy-vk9h``).

    ``process_id`` must use the SECOP II contract-dataset form ``CO1.BDOS.*``
    (the ``proceso_de_compra`` field). ``contract_id`` must use
    ``CO1.PCCNTR.*`` (the ``id_contrato`` field). Other SECOP prefixes are
    rejected explicitly to prevent silent empty results.
    """
    limit = _require_int("limit", limit, 1, MAX_LIMIT)
    offset = _require_int("offset", offset, 0, MAX_OFFSET)
    process_id = _clean_text("process_id", process_id, max_len=60)
    contract_id = _clean_text("contract_id", contract_id, max_len=60)
    entity = _clean_text("entity", entity, max_len=200)
    department = _clean_text("department", department, max_len=120)
    municipality = _clean_text("municipality", municipality, max_len=120)
    modality = _clean_text("modality", modality, max_len=160)
    status = _clean_text("status", status, max_len=160)
    view = _normalize_view(view)
    unspsc_code = _normalize_unspsc(unspsc)
    min_value_norm = _normalize_amount("min_value", min_value)
    max_value_norm = _normalize_amount("max_value", max_value)
    if (
        min_value_norm
        and max_value_norm
        and decimal.Decimal(min_value_norm) > decimal.Decimal(max_value_norm)
    ):
        raise ValueError("min_value must be lower than or equal to max_value")
    nit_value, nit_stripped = _normalize_nit(nit)

    if process_id and not _BDOS_RE.fullmatch(process_id.upper()):
        raise ValueError(
            "process_id must be a SECOP II contracts-dataset process id in the "
            "form CO1.BDOS.<digits>; CO1.REQ/CO1.NTC identifiers belong to the "
            "processes dataset, not proceso_de_compra"
        )
    if contract_id and not _PCCNTR_RE.fullmatch(contract_id.upper()):
        raise ValueError(
            "contract_id must be a SECOP II contract id in the form "
            "CO1.PCCNTR.<digits>"
        )
    process_id = process_id.upper()
    contract_id = contract_id.upper()

    notes: list[str] = [
        "Contract lookup uses proceso_de_compra in CO1.BDOS.* form and "
        "id_contrato in CO1.PCCNTR.* form, as published by SECOP II.",
    ]
    if nit_stripped:
        notes.append("The NIT check-digit suffix was ignored for dataset matching.")

    clauses: list[str] = []
    filters: dict[str, Any] = {}
    if process_id:
        clauses.append(f"proceso_de_compra = {_soql_str(process_id)}")
        filters["process_id"] = process_id
    if contract_id:
        clauses.append(f"id_contrato = {_soql_str(contract_id)}")
        filters["contract_id"] = contract_id
    if nit_value:
        clauses.append(f"nit_entidad = {_soql_str(nit_value)}")
        filters["nit"] = nit_value
    if department:
        clauses.append(_equivalence_clause("departamento", department))
        filters["department"] = department
    if municipality:
        clauses.append(_equivalence_clause("ciudad", municipality))
        filters["municipality"] = municipality
    if unspsc_code:
        clauses.append(
            "codigo_de_categoria_principal = "
            f"{_soql_str(f'V1.{unspsc_code}')}"
        )
        filters["unspsc"] = unspsc_code
    if modality:
        clauses.append(_equivalence_clause("modalidad_de_contratacion", modality))
        filters["modality"] = modality
    if status:
        clauses.append(_equivalence_clause("estado_contrato", status))
        filters["status"] = status
    if min_value_norm:
        clauses.append(f"valor_del_contrato >= {min_value_norm}")
        filters["min_value"] = min_value_norm
    if max_value_norm:
        clauses.append(f"valor_del_contrato <= {max_value_norm}")
        filters["max_value"] = max_value_norm
    if entity:
        entity_safe, changed = _sanitize_contains(entity)
        filters["entity"] = entity
        if entity_safe:
            clauses.append(
                f"contains(lower(nombre_entidad), {_soql_str(entity_safe.lower())})"
            )
            if changed:
                notes.append(
                    "The entity filter contained SQL wildcard characters (% or _); "
                    "they were treated as spaces to keep the query literal."
                )
        else:
            notes.append("The entity filter was empty after sanitisation and was ignored.")

    fields = _CONTRACT_COMPACT_FIELDS if view == "compact" else _CONTRACT_FIELDS
    params: list[tuple[str, str]] = []
    if clauses:
        params.append(("$where", " AND ".join(clauses)))
    params.append(("$select", _projection_select(fields)))
    params.append(("$limit", str(limit + 1)))
    params.append(("$offset", str(offset)))
    params.append(("$order", "fecha_de_firma DESC, :id"))

    rows, _status, _final_url = _http_get(
        DATASETS["contracts"]["dataset_id"],
        params,
        required_identifier="id_contrato",
    )
    _validate_rows(
        rows,
        dataset_id=DATASETS["contracts"]["dataset_id"],
        required_identifier="id_contrato",
    )
    items_raw, has_more, next_offset = _paginate(
        rows, limit=limit, offset=offset, item_key="id_contrato"
    )
    items, rejected_urls = _normalize_rows(items_raw, fields)
    if rejected_urls:
        notes.append(_rejected_url_note(rejected_urls))

    if department or municipality or modality or status:
        notes.append(
            "Structured text filters use exact or case-insensitive equality on "
            "the published value; they are not substring searches."
        )
    if unspsc_code:
        notes.append(
            f"The UNSPSC filter matches only the principal category code "
            f"V1.{unspsc_code}; codes listed under additional categories are "
            "not included."
        )
    if min_value_norm or max_value_norm:
        notes.append(
            "Value filters compare the reported numeric field valor_del_contrato "
            "using plain decimal bounds without thousands separators or exponent "
            "notation. The dataset does not establish currency or unit semantics, "
            "so confirm the amount in the official record."
        )
    if view == "compact":
        notes.append(
            "The compact view requests only identifiers, phase/status, amount, "
            "critical timestamps and the official link; the full view remains "
            "the default."
        )

    notes.extend(
        _common_notes(
            dataset_key="contracts",
            items=items,
            has_more=has_more,
            next_offset=next_offset,
            privacy=_contract_privacy_note(),
            status_note=(
                "estado_contrato is copied as published; it is not a real-time "
                "determination of contract status."
            ),
        )
    )

    envelope = _base_envelope(
        dataset_key="contracts",
        limit=limit,
        offset=offset,
        returned=len(items),
        has_more=has_more,
        next_offset=next_offset,
        filters=filters,
        order="fecha_de_firma DESC, :id",
    )
    envelope["view"] = view
    query = {
        "process_id": process_id,
        "contract_id": contract_id,
        "entity": entity,
        "nit": nit_value,
        "department": department,
        "municipality": municipality,
        "unspsc": unspsc_code or "",
        "modality": modality,
        "status": status,
        "min_value": min_value_norm or "",
        "max_value": max_value_norm or "",
        "view": view,
        "limit": limit,
        "offset": offset,
    }
    return _response(
        kind="contract_search",
        dataset_key="contracts",
        query=query,
        items=items,
        envelope=envelope,
        notes=notes,
    )


def sources() -> dict[str, Any]:
    """Return the verified official source catalogue used by this core."""
    items = []
    for key in ("processes", "contracts", "secop_i_processes"):
        meta = DATASETS[key]
        items.append(
            {
                "key": key,
                "dataset_id": meta["dataset_id"],
                "name": meta["name"],
                "api_url": meta["api_url"],
                "dataset_url": meta["dataset_url"],
                "attribution": meta["attribution"],
                "license": meta["license"],
                "license_url": meta["license_url"],
                "official_search_url": meta["official_search_url"],
                "portal_url": meta["portal_url"],
                "query_lane": meta["query_lane"],
            }
        )

    # The research lane owns the additional official datasets (for example PAA
    # and contract history). Import it lazily so this core keeps working if the
    # optional module is absent, and never perform network access here.
    try:
        from .research import research_sources
    except ModuleNotFoundError as exc:
        package = __package__ or "secop_colombia"
        if exc.name != f"{package}.research":
            raise
        research_items: list[dict[str, Any]] = []
    else:
        research_items = list(research_sources())

    # Research-catalogue entries can reference a dataset already listed by the
    # core (for example the contract dataset used for history). Keep the first
    # existing entry so the catalogue has one item per dataset_id.
    seen_dataset_ids = {
        item["dataset_id"]
        for item in items
        if isinstance(item, dict)
        and isinstance(item.get("dataset_id"), str)
        and item.get("dataset_id")
    }
    appended_research: list[dict[str, Any]] = []
    for item in research_items:
        if not isinstance(item, dict):
            continue
        dataset_id = item.get("dataset_id")
        if isinstance(dataset_id, str) and dataset_id:
            if dataset_id in seen_dataset_ids:
                continue
            seen_dataset_ids.add(dataset_id)
        appended_research.append(item)
    items.extend(appended_research)

    dataset_ids: list[str] = []
    for item in items:
        dataset_id = item.get("dataset_id") if isinstance(item, dict) else None
        if (
            isinstance(dataset_id, str)
            and dataset_id
            and dataset_id not in dataset_ids
        ):
            dataset_ids.append(dataset_id)

    notes = [
        "Static catalogue of verified official sources. This core queries the "
        "two SECOP II datasets; the research lane can query additional automated "
        "sources listed here.",
        "query_lane=True marks a source automated somewhere in this kit (core or "
        "research lane); query_lane=False marks a manual-only reference. "
        "Building this catalogue performs no network access.",
        "The SECOP I dataset f789-7hwg is listed as a verified manual reference "
        "only; it is not queried by this core.",
        "The official SECOP II portal (community.secop.gov.co) may block "
        "automated clients. Links are preserved, but result URLs are never "
        "dereferenced by this core.",
        "Dataset content is published under CC BY-SA 4.0 by Colombia Compra "
        "Eficiente. Verify current metadata and update frequency on "
        "www.datos.gov.co.",
    ]
    if appended_research:
        notes.append(
            "Additional research-lane sources are appended to this catalogue; "
            "they are read-only references, and duplicate dataset ids keep the "
            "first existing entry."
        )
    return {
        "ok": True,
        "kind": "sources",
        "dataset_id": None,
        "dataset_ids": dataset_ids,
        "source": {
            "catalog": "official SECOP public datasets",
            "attribution": _ATTRIBUTION,
            "license": _CC_LICENSE,
            "license_url": _CC_LICENSE_URL,
        },
        "retrieved_at": _utc_now(),
        "count": len(items),
        "items": items,
        "envelope": {"count": len(items)},
        "notes": notes,
        "official_links": dict(OFFICIAL_LINKS),
        "result_url_hosts": sorted(SECOP_RESULT_HOSTS),
    }
