"""Read-only research helpers for SECOP planning and contract history.

This module adds two bounded research lanes on top of :mod:`secop_colombia.core`:

* :func:`search_paa` queries the item-level SECOP II Plan Anual de
  Adquisiciones dataset (``9sue-ezhx``).
* :func:`get_contract_history` keeps the existing contract search as its base
  and reports process, modification and addition sources independently.

:func:`research_sources` is an offline catalogue; it performs no network
request.

Safety boundaries
-----------------
* The official Socrata transport from :mod:`secop_colombia.core` is reused
  (same HTTPS host, redirect refusal, bounded response size and optional app
  token). No URL returned by a dataset is fetched.
* Only published public fields are projected. Contact details, bank data,
  personal document numbers and free-text justification/purpose fields are
  deliberately excluded.
* PAA amounts are planning estimates. Contract modification amounts are
  reported per row and are never summed or inferred. An empty result is not
  treated as proof that a contract or process does not exist.
* Every history source reports ``present``, ``empty`` or ``error`` separately;
  a failed source is never converted into a zero-row success.
"""

from __future__ import annotations

import re
from typing import Any, Mapping, Sequence

__all__ = [
    "search_paa",
    "get_contract_history",
    "research_sources",
]

SOCRATA_HOST = "www.datos.gov.co"
SOCRATA_BASE = f"https://{SOCRATA_HOST}/resource"

_ATTRIBUTION = (
    "Agencia Nacional de Contratación Pública - Colombia Compra Eficiente"
)
_CC_LICENSE = "Creative Commons Attribution-ShareAlike 4.0 International (CC BY-SA 4.0)"
_CC_LICENSE_URL = "https://creativecommons.org/licenses/by-sa/4.0/"
_OFFICIAL_SEARCH_URL = "https://www.colombiacompra.gov.co/secop/secop-ii"
_PORTAL_URL = "https://community.secop.gov.co/"

_PAA_DATASET_ID = "9sue-ezhx"
_PAA_PAGE_SIZE = 100
_PAA_MAX_PAGES = 3
_PAA_MIN_YEAR = 2000
_PAA_MAX_YEAR = 2100
_PAA_MAX_SCAN_ROWS = _PAA_PAGE_SIZE * _PAA_MAX_PAGES
_HISTORY_MAX_LIMIT = 30
_UNSPSC_ITEM_RE = re.compile(
    r"(?<![A-Za-z0-9])(?:[Vv]1\.?)?([0-9]{8})(?![A-Za-z0-9])"
)

# PAA columns are projected explicitly so contact details and other personal
# fields in the upstream table never reach the caller.
_PAA_FIELDS: tuple[str, ...] = (
    "id",
    "identificador_unico",
    "descripcion",
    "nit_entidad",
    "nombre_entidad",
    "annio",
    "categorias_unspsc",
    "fecha_esperada_de_inicio",
    "fecha_esperada_de_recepcion",
    "valor_total_esperado",
    "valor_esperado_de_presupuesto",
    "version_del_paa",
    "fecha_version",
    "procesos_relacionados",
    "url_proceso",
)

_PAA_SELECT = ",".join(_PAA_FIELDS)

# History projections are intentionally narrow. ``descripcion`` and
# ``proposito_modificacion`` are free text and are not surfaced; ``valor_*``
# values are copied exactly as published, never aggregated.
_BASE_FIELDS: tuple[str, ...] = (
    "id_contrato",
    "proceso_de_compra",
    "referencia_del_contrato",
    "estado_contrato",
    "tipo_de_contrato",
    "modalidad_de_contratacion",
    "nit_entidad",
    "nombre_entidad",
    "codigo_de_categoria_principal",
    "codigo_entidad",
    "fecha_de_firma",
    "fecha_de_inicio_del_contrato",
    "fecha_de_fin_del_contrato",
    "valor_del_contrato",
    "valor_facturado",
    "valor_pagado",
    "valor_pendiente_de_pago",
    "ultima_actualizacion",
)

_HISTORY_FIELDS: dict[str, tuple[str, ...]] = {
    "contract_process": (
        "id_del_proceso",
        "id_contrato",
        "referencia_del_proceso",
        "fase",
        "estado_del_procedimiento",
        "precio_base",
        "valor_total_adjudicacion",
    ),
    "contract_modifications": (
        "id_contrato",
        "identificador_modificacion",
        "numero_version",
        "fecha_de_aprobacion",
        "fecha_creacion",
        "fecha_version",
        "valor_modificacion",
        "dias_extendidos",
        "estado_modificacion",
        "version_anterior_del_contrato",
    ),
    "contract_additions": (
        "identificador",
        "id_contrato",
        "tipo",
        "fecharegistro",
    ),
    "attachments_2026": (
        "n_mero_de_contrato",
        "id_documento",
        "extensi_n",
        "tamanno_archivo",
        "url_descarga_documento",
    ),
}

_HISTORY_ORDER: dict[str, str] = {
    "contract_process": ":id",
    "contract_modifications": "fecha_de_aprobacion DESC, :id",
    "contract_additions": "fecharegistro DESC, :id",
    "attachments_2026": ":id",
}

_HISTORY_DATASET: dict[str, str] = {
    "contract_process": "p6dx-8zbt",
    "contract_modifications": "u8cx-r425",
    "contract_additions": "cb9c-h8sn",
    "attachments_2026": "dmgg-8hin",
}

_HISTORY_IDENTITY_FIELD: dict[str, str] = {
    "contract_process": "id_contrato",
    "contract_modifications": "id_contrato",
    "contract_additions": "id_contrato",
    "attachments_2026": "n_mero_de_contrato",
}


def _catalog_item(
    *,
    key: str,
    dataset_id: str,
    name: str,
    dataset_url: str,
    query_lane: bool,
    role: str,
    note: str = "",
    manual_only: bool = False,
    extras: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    item: dict[str, Any] = {
        "key": key,
        "dataset_id": dataset_id,
        "name": name,
        "api_url": f"{SOCRATA_BASE}/{dataset_id}.json",
        "dataset_url": dataset_url,
        "attribution": _ATTRIBUTION,
        "license": _CC_LICENSE,
        "license_url": _CC_LICENSE_URL,
        "official_search_url": _OFFICIAL_SEARCH_URL,
        "portal_url": _PORTAL_URL,
        "query_lane": query_lane,
        "role": role,
    }
    if note:
        item["note"] = note
    if manual_only:
        item["manual_only"] = True
    if extras:
        item.update(extras)
    return item


_CATALOG: tuple[dict[str, Any], ...] = (
    _catalog_item(
        key="paa",
        dataset_id=_PAA_DATASET_ID,
        name="SECOPII - Plan Anual De Adquisiciones Detalle",
        dataset_url="https://www.datos.gov.co/d/9sue-ezhx",
        query_lane=True,
        role="planning",
        note=(
            "Item-level PAA detail. The header-only dataset b6m4-qgqv is not "
            "queried; expected month text and values are planning information."
        ),
        extras={"year_min": _PAA_MIN_YEAR, "year_max": _PAA_MAX_YEAR},
    ),
    _catalog_item(
        key="contracts",
        dataset_id="jbjy-vk9h",
        name="SECOP II - Contratos Electrónicos",
        dataset_url="https://www.datos.gov.co/d/jbjy-vk9h",
        query_lane=True,
        role="contract_base",
        note="Base contract search used by get_contract_history.",
    ),
    _catalog_item(
        key="contract_process",
        dataset_id="p6dx-8zbt",
        name="SECOP II - Procesos de Contratación",
        dataset_url="https://www.datos.gov.co/d/p6dx-8zbt",
        query_lane=True,
        role="contract_history_process",
        note=(
            "Process-side history is matched only by the exact id_contrato "
            "field; no fuzzy text, reference or portfolio join is used."
        ),
    ),
    _catalog_item(
        key="contract_modifications",
        dataset_id="u8cx-r425",
        name="SECOP II - Modificaciones a contratos",
        dataset_url="https://www.datos.gov.co/d/u8cx-r425",
        query_lane=True,
        role="contract_history",
        note=(
            "Per-row reported modifications. valor_modificacion is not "
            "necessarily an addition and is never summed by this module."
        ),
    ),
    _catalog_item(
        key="contract_additions",
        dataset_id="cb9c-h8sn",
        name="SECOP II - Adiciones",
        dataset_url="https://www.datos.gov.co/d/cb9c-h8sn",
        query_lane=True,
        role="contract_history",
        note=(
            "Addition/modification events only. This dataset does not carry "
            "structured amounts or days."
        ),
    ),
    _catalog_item(
        key="contract_execution",
        dataset_id="mfmm-jqmq",
        name="SECOP II - Ejecución Contratos",
        dataset_url="https://www.datos.gov.co/d/mfmm-jqmq",
        query_lane=False,
        role="reference",
        note=(
            "Catalogued as a manual reference; execution and invoicing are not "
            "queried by get_contract_history to keep the fan-out bounded."
        ),
        manual_only=True,
    ),
    _catalog_item(
        key="attachments_2026",
        dataset_id="dmgg-8hin",
        name="SECOP II - Archivos Descarga Historico 2026",
        dataset_url="https://www.datos.gov.co/d/dmgg-8hin",
        query_lane=True,
        role="contract_history_attachments",
        note=(
            "2026 attachment index only. Rows use exact "
            "n_mero_de_contrato=PCCNTR equality; no human-reference fallback. "
            "Absence is not evidence that no attachments exist. Only document "
            "id, extension, size and an allowlisted HTTPS link are surfaced; "
            "document names/descriptions are omitted and links are never "
            "downloaded or dereferenced."
        ),
    ),
)


def _catalog_by_key() -> dict[str, dict[str, Any]]:
    return {str(item["key"]): item for item in _CATALOG}


def _core() -> Any:
    """Import the pinned transport/core lazily, as required by the contract."""
    from . import core

    return core


def research_sources() -> list[dict[str, Any]]:
    """Return the offline, static catalogue of official research sources.

    No network access is performed. Each entry includes the required
    provenance fields ``key``, ``dataset_id``, ``name``, ``api_url``,
    ``dataset_url``, ``attribution``, ``license``, ``license_url`` and
    ``query_lane``, plus catalogue extras such as ``role``, ``note`` and
    ``manual_only``.
    """
    return [dict(item) for item in _CATALOG]


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------


def _source(key: str) -> dict[str, Any]:
    meta = _catalog_by_key()[key]
    return dict(meta)


def _normalize_unspsc(core: Any, value: Any) -> str:
    """Normalise an UNSPSC input to a 2-8 digit token.

    ``V1.``/``V1`` version prefixes are accepted and stripped. Full 8-digit
    codes are matched as exact members of ``categorias_unspsc``; shorter
    inputs act as family prefixes. The caller is told which mode applied.
    """
    text = core._clean_text("unspsc", value, max_len=24)
    if not text:
        return ""
    stripped = re.sub(r"^\s*[Vv]1?[.\s_-]*", "", text)
    stripped = re.sub(r"\s+", "", stripped)
    if not re.fullmatch(r"[0-9]+", stripped):
        raise ValueError("unspsc must contain only ASCII digits, optionally prefixed by V1.")
    if len(stripped) < 2 or len(stripped) > 8:
        raise ValueError("unspsc must contain between 2 and 8 digits")
    return stripped


def _unspsc_tokens(value: Any) -> tuple[str, ...]:
    if not isinstance(value, str):
        return ()
    return tuple(match[1] for match in _UNSPSC_ITEM_RE.finditer(value))


def _unspsc_matches(value: Any, code: str) -> bool:
    """Return True only for a whole-token membership match.

    Using ``contains`` upstream alone would accept substring collisions such as
    ``76111500`` inside ``176111500``. The local token check prevents that.
    """
    tokens = _unspsc_tokens(value)
    if len(code) == 8:
        return code in tokens
    return any(token.startswith(code) for token in tokens)


def _project_paa_row(core: Any, row: Mapping[str, Any]) -> tuple[dict[str, Any], bool]:
    item: dict[str, Any] = {
        field: row[field]
        for field in _PAA_FIELDS
        if field in row and row[field] is not None
    }
    # Socrata commonly serialises numeric columns as strings. These two fields
    # are counts/years used for filtering and display, not money.
    for field in ("annio", "version_del_paa"):
        value = item.get(field)
        if isinstance(value, str) and re.fullmatch(r"[0-9]+", value.strip()):
            item[field] = int(value.strip())

    # Never leave the raw url_proceso value in the projected item. The URL is
    # optional and is re-added only after the official-host allowlist check.
    item.pop("url_proceso", None)
    url, rejected = core._safe_result_url(row.get("url_proceso"))
    if url:
        item["url_proceso"] = url
    return item, rejected


def _project_history_row(
    core: Any, key: str, row: Mapping[str, Any]
) -> tuple[dict[str, Any], bool]:
    fields = _HISTORY_FIELDS[key]
    item = {
        field: row[field]
        for field in fields
        if field in row and row[field] is not None
    }
    # Never keep the raw URL object/string. It is re-added only after the
    # official-host allowlist check, exactly as in the PAA projection.
    item.pop("url_descarga_documento", None)
    url, rejected = core._safe_result_url(row.get("url_descarga_documento"))
    if url:
        item["url_descarga_documento"] = url
    return item, rejected


# ---------------------------------------------------------------------------
# PAA search
# ---------------------------------------------------------------------------


def _paa_base_params(clauses: list[str]) -> list[tuple[str, str]]:
    params: list[tuple[str, str]] = [("$select", _PAA_SELECT)]
    if clauses:
        params.append(("$where", " AND ".join(clauses)))
    params.append(("$order", "fecha_version DESC, :id"))
    return params


def _scan_paa(
    core: Any,
    base_params: Sequence[tuple[str, str]],
    *,
    unspsc_code: str,
    offset: int,
    limit: int,
) -> tuple[list[dict[str, Any]], int, int, bool, bool]:
    """Scan a tightly bounded number of PAA pages and return filtered matches.

    Returns ``(matches, scanned_rows, scanned_pages, page_cap_hit,
    exhausted)``. The bounded window is deliberately small (three pages by
    default) so a filtered request cannot stall for several minutes.
    """
    matches: list[dict[str, Any]] = []
    scanned_rows = 0
    scanned_pages = 0
    exhausted = False

    while scanned_pages < _PAA_MAX_PAGES:
        params = list(base_params) + [
            ("$limit", str(_PAA_PAGE_SIZE)),
            ("$offset", str(scanned_rows)),
        ]
        rows, _status, _final_url = core._http_get(
            _PAA_DATASET_ID,
            params,
            required_identifier="id",
        )
        scanned_pages += 1
        scanned_rows += len(rows)
        if not rows:
            exhausted = True
            break
        for row in rows:
            if _unspsc_matches(row.get("categorias_unspsc"), unspsc_code):
                matches.append(row)
        if len(rows) < _PAA_PAGE_SIZE:
            exhausted = True
            break
        if len(matches) >= offset + limit + 1:
            break

    page_cap_hit = (
        scanned_pages >= _PAA_MAX_PAGES
        and not exhausted
        and len(matches) < offset + limit + 1
    )
    return matches, scanned_rows, scanned_pages, page_cap_hit, exhausted


def _paa_notes(
    *,
    items: list[dict[str, Any]],
    has_more: bool,
    next_offset: int | None,
    scan_truncated: bool,
    scanned_pages: int,
    unspsc_code: str,
    rejected_urls: int,
    nit_stripped: bool,
    text_sanitized: bool,
    entity_sanitized: bool,
    year_only: bool,
) -> list[str]:
    notes = [
        "Read-only item-level query against the official PAA detail dataset "
        f"{_PAA_DATASET_ID} on www.datos.gov.co. The header-only PAA dataset is "
        "not queried.",
        "The PAA is planning information. An expected amount or expected month "
        "is not an open tender, an award, a budget commitment or a certified "
        "deadline; verify the process, documents and dates on the official "
        "portal.",
        "Rows are PAA item versions. This search does not infer the latest "
        "version per identificador_unico across pages; use version_del_paa and "
        "fecha_version explicitly.",
        "fecha_esperada_de_inicio and fecha_esperada_de_recepcion are published "
        "as month text, not exact or certified dates.",
        "valor_total_esperado and valor_esperado_de_presupuesto are distinct "
        "expected planning amounts. They are not awards, payments or "
        "modifications, and this module never sums them.",
        "Contact names, telephone numbers, e-mail addresses and other personal "
        "fields from the PAA table are intentionally omitted. The optional "
        "official url_proceso is preserved but never dereferenced.",
    ]
    if text_sanitized:
        notes.append(
            "The text filter contained SQL wildcard characters (% or _); they "
            "were treated as spaces to keep the description match literal."
        )
    if entity_sanitized:
        notes.append(
            "The entity filter contained SQL wildcard characters (% or _); they "
            "were treated as spaces to keep the entity match literal."
        )
    if nit_stripped:
        notes.append("The NIT check-digit suffix was ignored for dataset matching.")
    if year_only:
        notes.append(
            "A year-only PAA query is broad. Add entity, NIT, text or UNSPSC "
            "filters to narrow the planning search."
        )
    if unspsc_code:
        mode = "exact 8-digit membership" if len(unspsc_code) == 8 else "family prefix"
        notes.append(
            f"The UNSPSC filter was applied as {mode} in the published "
            "categorias_unspsc text; a server-side contains prefilter is "
            "corrected by a local whole-token check to avoid substring "
            "collisions."
        )
    if rejected_urls:
        notes.append(
            f"Omitted {rejected_urls} url_proceso value(s) that were not HTTPS "
            "on an allowlisted official SECOP host; no URL was dereferenced."
        )
    if not items:
        if scan_truncated:
            notes.append(
                "The bounded page scan stopped before the requested offset/page "
                "was filled. This is not a confirmed empty result; refine the "
                "filters or lower the offset."
            )
        else:
            notes.append(
                "Zero rows were returned. This is an empty result, not an "
                "upstream failure. It applies only to this query and offset; "
                "it does not prove that a plan has not been published."
            )
    if has_more:
        notes.append(
            f"Results were truncated to the page size. More matching PAA rows "
            f"may exist; continue with offset={next_offset}."
        )
    elif scan_truncated:
        notes.append(
            f"The bounded scan reached the {_PAA_MAX_PAGES}-page cap before "
            "confirming the end of the filtered result set (up to "
            f"{scanned_pages} page(s) scanned)."
        )
    return notes


def search_paa(
    *,
    text: str = "",
    entity: str = "",
    nit: str = "",
    year: int | None = None,
    unspsc: str = "",
    limit: int = 20,
    offset: int = 0,
) -> dict[str, Any]:
    """Search the item-level SECOP II Plan Anual de Adquisiciones (PAA).

    At least one of ``text``, ``entity``, ``nit``, ``year`` or ``unspsc`` is
    required. A year-only query is allowed but is reported as broad. Results
    are bounded pages of the official ``9sue-ezhx`` dataset.
    """
    core = _core()
    limit = core._require_int("limit", limit, 1, core.MAX_LIMIT)
    offset = core._require_int("offset", offset, 0, core.MAX_OFFSET)
    text = core._clean_text("text", text, max_len=200)
    entity = core._clean_text("entity", entity, max_len=200)
    nit_value, nit_stripped = core._normalize_nit(nit)
    if year is not None:
        year = core._require_int("year", year, _PAA_MIN_YEAR, _PAA_MAX_YEAR)
    unspsc_code = _normalize_unspsc(core, unspsc)

    notes: list[str] = []
    clauses: list[str] = []
    filters: dict[str, Any] = {}
    text_sanitized = False
    entity_sanitized = False

    if text:
        text_safe, changed = core._sanitize_contains(text)
        text_sanitized = changed
        filters["text"] = text
        if text_safe:
            clauses.append(
                f"contains(lower(descripcion), {core._soql_str(text_safe.lower())})"
            )
        else:
            notes.append("The text filter was empty after sanitisation and was ignored.")
    if entity:
        entity_safe, changed = core._sanitize_contains(entity)
        entity_sanitized = changed
        filters["entity"] = entity
        if entity_safe:
            clauses.append(
                "contains(lower(nombre_entidad), "
                f"{core._soql_str(entity_safe.lower())})"
            )
        else:
            notes.append("The entity filter was empty after sanitisation and was ignored.")
    if nit_value:
        clauses.append(f"nit_entidad = {core._soql_str(nit_value)}")
        filters["nit"] = nit_value
    if year is not None:
        clauses.append(f"annio = {year}")
        filters["year"] = year
    if unspsc_code:
        clauses.append(
            f"contains(categorias_unspsc, {core._soql_str(unspsc_code)})"
        )
        filters["unspsc"] = unspsc_code

    if not clauses:
        raise ValueError(
            "search_paa requires at least one filter: text, entity, nit, year "
            "or unspsc"
        )

    year_only = bool(
        year is not None and not (text or entity or nit_value or unspsc_code)
    )
    base_params = _paa_base_params(clauses)

    if unspsc_code:
        if offset >= _PAA_MAX_SCAN_ROWS:
            raise ValueError(
                "offset is too large for a filtered UNSPSC scan; the bounded "
                f"scan window is {_PAA_MAX_SCAN_ROWS} rows. Use a smaller "
                "offset or narrow text/entity/NIT/year filters."
            )
        (
            matches,
            scanned_rows,
            scanned_pages,
            page_cap_hit,
            scan_exhausted,
        ) = _scan_paa(
            core,
            base_params,
            unspsc_code=unspsc_code,
            offset=offset,
            limit=limit,
        )
        visible_raw = matches[offset : offset + limit]
        has_more = len(matches) > offset + limit
        scan_truncated = bool(page_cap_hit and not has_more)
    else:
        params = list(base_params) + [
            ("$limit", str(limit + 1)),
            ("$offset", str(offset)),
        ]
        rows, _status, _final_url = core._http_get(
            _PAA_DATASET_ID,
            params,
            required_identifier="id",
        )
        scanned_rows = len(rows)
        scanned_pages = 1
        has_more = len(rows) > limit
        visible_raw = rows[:limit]
        scan_truncated = False
        scan_exhausted = not has_more

    items: list[dict[str, Any]] = []
    rejected_urls = 0
    for row in visible_raw:
        item, rejected = _project_paa_row(core, row)
        items.append(item)
        rejected_urls += int(rejected)

    next_offset = offset + len(items) if has_more else None

    notes.extend(
        _paa_notes(
            items=items,
            has_more=has_more,
            next_offset=next_offset,
            scan_truncated=scan_truncated,
            scanned_pages=scanned_pages,
            unspsc_code=unspsc_code,
            rejected_urls=rejected_urls,
            nit_stripped=nit_stripped,
            text_sanitized=text_sanitized,
            entity_sanitized=entity_sanitized,
            year_only=year_only,
        )
    )

    source = _source("paa")
    envelope = {
        "dataset_id": _PAA_DATASET_ID,
        "limit": limit,
        "offset": offset,
        "returned": len(items),
        "has_more": has_more,
        "next_offset": next_offset,
        "truncated": bool(has_more or scan_truncated),
        "scan_truncated": scan_truncated,
        "scan_exhausted": scan_exhausted,
        "scanned_pages": scanned_pages,
        "scanned_rows": scanned_rows,
        "filters": dict(filters),
        "order": "fecha_version DESC, :id",
        "select_fields": list(_PAA_FIELDS),
    }
    query = {
        "text": text,
        "entity": entity,
        "nit": nit_value,
        "year": year,
        "unspsc": unspsc_code,
        "unspsc_mode": (
            "exact" if len(unspsc_code) == 8
            else ("family_prefix" if unspsc_code else "none")
        ),
        "limit": limit,
        "offset": offset,
    }
    return {
        "ok": True,
        "kind": "paa_search",
        "dataset_id": _PAA_DATASET_ID,
        "dataset_name": source["name"],
        "source": source,
        "retrieved_at": core._utc_now(),
        "query": query,
        "count": len(items),
        "items": items,
        "envelope": envelope,
        "notes": notes,
    }


# ---------------------------------------------------------------------------
# Contract history
# ---------------------------------------------------------------------------


def _error_detail(exc: BaseException, dataset_id: str) -> dict[str, Any]:
    return {
        "message": str(exc),
        "dataset_id": getattr(exc, "dataset_id", None) or dataset_id,
        "status": getattr(exc, "status", None),
    }


def _history_source(
    core: Any,
    key: str,
    contract_id: str,
    limit: int,
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """Query one history source and return ``(entry, error_or_None)``."""
    meta = _source(key)
    dataset_id = _HISTORY_DATASET[key]
    fields = _HISTORY_FIELDS[key]
    identity_field = _HISTORY_IDENTITY_FIELD[key]
    params: list[tuple[str, str]] = [
        ("$select", ",".join(fields)),
        ("$where", f"{identity_field} = {core._soql_str(contract_id)}"),
        ("$limit", str(limit + 1)),
        ("$order", _HISTORY_ORDER[key]),
    ]
    try:
        rows, _status, _final_url = core._http_get(
            dataset_id,
            params,
            required_identifier=identity_field,
        )
    except core.SecopError as exc:
        detail = _error_detail(exc, dataset_id)
        meta.update(
            {
                "status": "error",
                "count": None,
                "returned": None,
                "truncated": False,
                "error": detail,
            }
        )
        return meta, {
            "source": key,
            "dataset_id": dataset_id,
            **detail,
        }

    # Defensive exact-identity check. The SoQL predicate already requires
    # equality; any unexpected row is a source-level mismatch. Do not mark the
    # source empty and do not attach a possibly contaminated row set.
    matched = [
        row for row in rows if row.get(identity_field) == contract_id
    ]
    dropped = len(rows) - len(matched)
    if dropped:
        detail = {
            "message": (
                f"{key} returned {dropped} row(s) whose {identity_field} did "
                f"not match '{contract_id}' exactly"
            ),
            "dataset_id": dataset_id,
            "status": None,
            "reason": "identity_mismatch",
            "expected": contract_id,
            "unexpected_rows": dropped,
        }
        meta.update(
            {
                "status": "error",
                "count": None,
                "returned": None,
                "truncated": False,
                "error": detail,
            }
        )
        return meta, {
            "source": key,
            "dataset_id": dataset_id,
            **detail,
        }

    visible = matched[:limit]
    items: list[dict[str, Any]] = []
    rejected_urls = 0
    for row in visible:
        item, rejected = _project_history_row(core, key, row)
        items.append(item)
        rejected_urls += int(rejected)
    has_more = len(matched) > limit
    meta.update(
        {
            "status": "present" if items else "empty",
            "count": len(items),
            "returned": len(items),
            "truncated": has_more,
            "limit": limit,
            "items": items,
        }
    )
    if rejected_urls:
        meta["rejected_urls"] = rejected_urls
        meta.setdefault("note", "")
        meta["note"] = (
            (meta["note"] + " ").strip()
            + f"Omitted {rejected_urls} non-allowlisted HTTPS download URL(s); "
            "no URL was dereferenced."
        ).strip()
    return meta, None


def _base_entry(
    core: Any,
    contract_id: str,
    limit: int,
) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, Any] | None]:
    """Run the existing compact contract search as the base history source."""
    meta = _source("contracts")
    try:
        result = core.search_contracts(
            contract_id=contract_id,
            limit=1,
            view="compact",
        )
    except core.SecopError as exc:
        detail = _error_detail(exc, "jbjy-vk9h")
        meta.update(
            {
                "status": "error",
                "count": None,
                "returned": None,
                "truncated": False,
                "error": detail,
            }
        )
        return meta, [], {
            "source": "contracts",
            "dataset_id": "jbjy-vk9h",
            **detail,
        }

    raw_items = list(result.get("items") or [])
    if any(not isinstance(row, Mapping) for row in raw_items):
        detail = {
            "message": "contracts returned a non-object row",
            "dataset_id": "jbjy-vk9h",
            "status": None,
            "reason": "invalid_row",
        }
        meta.update(
            {
                "status": "error",
                "count": None,
                "returned": None,
                "truncated": False,
                "error": detail,
            }
        )
        return meta, [], {
            "source": "contracts",
            "dataset_id": "jbjy-vk9h",
            **detail,
        }
    items = [
        {
            field: row[field]
            for field in _BASE_FIELDS
            if field in row and row[field] is not None
        }
        for row in raw_items
    ]
    source = result.get("source")
    if isinstance(source, Mapping):
        merged = dict(meta)
        merged.update(
            {
                key: value
                for key, value in source.items()
                if key
                in {
                    "dataset_id",
                    "name",
                    "api_url",
                    "dataset_url",
                    "attribution",
                    "license",
                    "license_url",
                    "official_search_url",
                    "portal_url",
                }
            }
        )
        meta = merged
    mismatched = [
        item for item in items if item.get("id_contrato") != contract_id
    ]
    if mismatched:
        detail = {
            "message": (
                f"contracts returned {len(mismatched)} row(s) whose id_contrato "
                f"did not match '{contract_id}' exactly"
            ),
            "dataset_id": "jbjy-vk9h",
            "status": None,
            "reason": "identity_mismatch",
            "expected": contract_id,
            "unexpected_rows": len(mismatched),
        }
        meta.update(
            {
                "status": "error",
                "count": None,
                "returned": None,
                "truncated": False,
                "error": detail,
            }
        )
        return meta, [], {
            "source": "contracts",
            "dataset_id": "jbjy-vk9h",
            **detail,
        }
    envelope = result.get("envelope") or {}
    meta.update(
        {
            "status": "present" if items else "empty",
            "count": len(items),
            "returned": len(items),
            "truncated": bool(envelope.get("truncated", False)),
            "limit": 1,
            "items": items,
        }
    )
    return meta, items, None


def get_contract_history(
    contract_id: str,
    *,
    limit: int = 10,
) -> dict[str, Any]:
    """Return a bounded, source-by-source history for a SECOP II contract.

    The existing ``jbjy-vk9h`` contract search is the base source. A separate
    exact ``p6dx-8zbt`` process row, ``u8cx-r425`` modifications,
    ``cb9c-h8sn`` addition events and the 2026 ``dmgg-8hin`` attachment index
    are queried independently. Each source reports ``present``, ``empty`` or
    ``error``; complementary failures produce a partial result rather than
    turning into zero rows.
    """
    core = _core()
    limit = core._require_int("limit", limit, 1, _HISTORY_MAX_LIMIT)
    cleaned = core._clean_text(
        "contract_id", contract_id, max_len=60, allow_empty=False
    )
    normalized = cleaned.upper()
    if not core._PCCNTR_RE.fullmatch(normalized):
        raise ValueError(
            "contract_id must be a SECOP II contract id in the form "
            "CO1.PCCNTR.<digits>"
        )
    contract_id = normalized

    notes: list[str] = [
        "Read-only contract history assembled from official datasets; each "
        "source is queried independently and its outcome is reported "
        "separately.",
        "Per-source status is present, empty or error. A failed source is "
        "never converted into an empty result.",
        "The SECOP II contract export (jbjy-vk9h) can omit a contract that "
        "exists on the official portal; an empty base result is not proof that "
        "the contract does not exist.",
        "Base contract rows are requested with view='compact' and are "
        "defensively projected to public identifiers, status, dates and "
        "contract-value fields. Free-text description/object fields are "
        "omitted.",
        "Process history (p6dx-8zbt) is matched only by the exact id_contrato "
        "field. No fuzzy text, contract-reference or portfolio join is used. "
        "precio_base and valor_total_adjudicacion are process-side amounts, "
        "not contract modifications.",
        "valor_modificacion (u8cx-r425) is copied per row as reported and is "
        "not summed or interpreted as an increment. dias_extendidos is also a "
        "per-row report. Verify the signed modification documents before "
        "reconciling amounts or dates.",
        "The contract value (jbjy-vk9h valor_del_contrato) is distinct from "
        "process amounts and modification reports; do not add reported "
        "modifications to it without confirming the current contract value and "
        "documents.",
        "cb9c-h8sn identifies addition/modification events only; it does not "
        "carry structured amounts or days.",
        "Attachments (dmgg-8hin) are queried in the 2026 index only, using "
        "exact n_mero_de_contrato=PCCNTR equality with no human-reference "
        "fallback. Absence of 2026 rows is not evidence that no attachments "
        "exist. Only document id, extension, size and an allowlisted HTTPS "
        "link are surfaced; document names/descriptions are omitted and links "
        "are never downloaded or dereferenced.",
        "Bank details, personal document numbers, contact fields and free-text "
        "purpose/description fields are intentionally omitted.",
        "History performs at most five sequential source requests, preserving "
        "deterministic source order; each request is bounded by the shared "
        "core timeout. No background work or automatic URL download is "
        "started.",
    ]

    sources: dict[str, dict[str, Any]] = {}
    errors: list[dict[str, Any]] = []

    base_entry, base_items, base_error = _base_entry(core, contract_id, limit)
    sources["contracts"] = base_entry
    if base_error is not None:
        errors.append(base_error)
        notes.append(
            "The base contract source failed. Complementary rows may still be "
            "shown, but the contract identity is not confirmed by jbjy-vk9h."
        )
        if base_error.get("reason") == "identity_mismatch":
            notes.append(
                "The base contract source returned a different contract "
                "identity despite the exact predicate; its rows were not "
                "attached and it is not reported as empty."
            )

    for key in (
        "contract_process",
        "contract_modifications",
        "contract_additions",
        "attachments_2026",
    ):
        entry, error = _history_source(core, key, contract_id, limit)
        sources[key] = entry
        if error is not None:
            errors.append(error)
            notes.append(
                f"Source {key} ({entry['dataset_id']}) failed and is reported as "
                "an error, not as zero rows."
            )
            if error.get("reason") == "identity_mismatch":
                notes.append(
                    f"Source {key} returned rows with a different contract "
                    "identity despite the server equality predicate; no rows "
                    "from that source were attached and the source is not "
                    "reported as empty."
                )

    base_ok = sources["contracts"]["status"] != "error"
    partial = any(entry["status"] == "error" for entry in sources.values())
    if partial:
        notes.append(
            "This is a partial history: at least one source failed. See the "
            "per-source status and errors list."
        )
    if sources["contract_process"]["status"] == "empty":
        notes.append(
            "No p6dx-8zbt process row was returned for this exact id_contrato. "
            "The process export may not link every contract; this is not proof "
            "of nonexistence."
        )
    if sources["attachments_2026"]["status"] == "empty":
        notes.append(
            "No 2026 attachment-index rows were returned for this exact "
            "n_mero_de_contrato. The 2026 index is partial by year and absence "
            "is not evidence that no attachments exist."
        )
    for key, entry in sources.items():
        if entry.get("truncated"):
            notes.append(
                f"Source {key} was truncated to {limit} row(s); increase limit "
                f"(max {_HISTORY_MAX_LIMIT}) for more."
            )

    source = sources["contracts"]
    envelope = {
        "contract_id": contract_id,
        "limit": limit,
        "source_statuses": {
            key: entry["status"] for key, entry in sources.items()
        },
        "source_count": len(sources),
        "partial": partial,
        "truncated": any(entry.get("truncated") for entry in sources.values()),
        "count": len(base_items),
    }
    result: dict[str, Any] = {
        "ok": base_ok,
        "kind": "contract_history",
        "dataset_id": "jbjy-vk9h",
        "dataset_name": source.get("name"),
        "source": source,
        "retrieved_at": core._utc_now(),
        "query": {
            "contract_id": contract_id,
            "limit": limit,
            "sources": list(sources.keys()),
        },
        "count": len(base_items),
        "items": base_items,
        "sources": sources,
        "envelope": envelope,
        "notes": notes,
        "errors": errors,
    }
    if not base_ok:
        result["error"] = (
            "The base contract source (jbjy-vk9h) failed; see "
            "sources.contracts.error."
        )
    return result
