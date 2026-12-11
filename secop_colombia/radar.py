"""Resumable, bounded radar sweep over the official SECOP public sources.

The radar is a thin orchestration layer on top of :mod:`secop_colombia.core`
and :mod:`secop_colombia.research`.  It never talks to the network itself and
it never stores raw upstream rows.

Design contract
---------------
* ``run_radar(config_path, state_path, *, max_pages=12)`` returns a
  JSON-serialisable summary.  It does not print anything and it does not return
  the matching rows (only counters and per-lane state).
* ``max_pages`` is the number of **new page attempts per lane per call**.  The
  whole call is additionally bounded by :data:`MAX_PAGES_PER_RUN`; a lane that
  cannot finish inside that budget is reported as ``partial`` so a later call
  can resume it.
* Lanes run sequentially and independently.  An upstream/argument failure in
  one lane is recorded there and never discards the pages already stored for
  that lane or the work done by the other lanes.
* The state file is checkpointed once per page/result with an atomic replacement
  (temporary file in the same directory + :func:`os.replace`).  It is meant for
  a single local writer.
* Resuming starts each unfinished lane at its persisted offset, so pages
  already confirmed are not requested again.
* The state stores pages with only public compact projections:

  - ``processes`` and ``contracts`` always use the core ``view="compact"`` and
    are re-projected onto the compact field whitelist plus the already
    validated official ``urlproceso`` anchor.
  - ``paa`` stores the research-lane PAA projection, including the validated
    ``url_proceso`` anchor.  Contact fields, provider identifiers and raw
    upstream rows are never persisted.

* Counters keep the official unit of each source.  ``processes`` uses
  ``id_del_proceso``, ``contracts`` uses ``id_contrato`` and ``paa`` uses the
  row ``id`` (falling back to ``identificador_unico`` + ``version_del_paa``).
  Different PAA versions are different units; republications are never merged
  by amount, title or similarity.  Values are copied, never summed.
* Pagination is only advanced when ``next_offset`` equals ``offset + len(rows)``
  for a page that reports ``has_more=true``.  ``has_more=false`` requires no
  ``next_offset`` and no contradictory ``truncated`` signal (except PAA
  ``scan_truncated``).  Incompatible signals are recorded as errors and are
  never reported as a complete lane.

Configuration
-------------
::

    {
      "lanes": [
        {"id": "unique-lane-id", "source": "processes",
         "filters": {"text": "exequial"}, "page_size": 100}
      ]
    }

``source`` must be one of ``processes``, ``contracts`` or ``paa``.  ``filters``
accepts exactly the keyword arguments of the corresponding standard function,
except ``limit``/``offset`` (pagination is owned by the radar) and ``view``
(the compact view is fixed).  ``page_size`` is optional and defaults to
:data:`DEFAULT_PAGE_SIZE`; it must be between 1 and :data:`MAX_PAGE_SIZE`.

Invalid configuration or state raises :class:`ValueError`.  ``state_path`` must
not resolve to ``config_path`` (including aliases, hard links or symlinks).  If
an existing state belongs to a different lane set or a lane changes source,
filters or page size, ``run_radar`` raises :class:`ValueError` and leaves the
state file untouched; use a new state file.  Reordering the same lanes is
allowed.
"""

from __future__ import annotations

import inspect
import json
import os
import tempfile
from typing import Any, Mapping, Sequence

from . import core, research

__all__ = ["run_radar"]

STATE_VERSION = 2
KIND = "radar_sweep"
SUPPORTED_SOURCES = ("processes", "contracts", "paa")

#: Default number of rows requested per page when a lane omits ``page_size``.
DEFAULT_PAGE_SIZE = 100
#: Maximum rows per page accepted in a lane configuration.
MAX_PAGE_SIZE = 100
#: Hard per-lane cap for the ``max_pages`` option (per call).
MAX_PAGES_PER_LANE = 50
#: Hard cap on page attempts across every lane in one call.
MAX_PAGES_PER_RUN = 100
#: Configuration size guard.
MAX_LANES = 20

_SOURCE_MODULES: dict[str, Any] = {
    "processes": core,
    "contracts": core,
    "paa": research,
}
_SOURCE_FUNCTIONS: dict[str, str] = {
    "processes": "search_processes",
    "contracts": "search_contracts",
    "paa": "search_paa",
}


def _filter_names(function: Any) -> frozenset[str]:
    """Return the keyword filters accepted by a standard source function."""

    names: list[str] = []
    for name, parameter in inspect.signature(function).parameters.items():
        if parameter.kind in (
            inspect.Parameter.VAR_KEYWORD,
            inspect.Parameter.VAR_POSITIONAL,
        ):
            continue
        if name in {"limit", "offset", "view"}:
            continue
        names.append(name)
    return frozenset(names)


_ALLOWED_FILTERS: dict[str, frozenset[str]] = {
    source: _filter_names(getattr(module, _SOURCE_FUNCTIONS[source]))
    for source, module in _SOURCE_MODULES.items()
}

# Compact projections persisted in the state.  The official anchors are copied
# only after a defensive re-check.
_STATE_FIELDS: dict[str, tuple[str, ...]] = {
    "processes": tuple(dict.fromkeys((*core._PROCESS_COMPACT_FIELDS, "urlproceso"))),
    "contracts": tuple(dict.fromkeys((*core._CONTRACT_COMPACT_FIELDS, "urlproceso"))),
    "paa": tuple(research._PAA_FIELDS),
}

_STATUSES = frozenset({"pending", "complete", "partial", "failed"})


# ---------------------------------------------------------------------------
# Validation and state loading
# ---------------------------------------------------------------------------


def _read_json(path: os.PathLike[str] | str, *, missing_ok: bool, label: str) -> Any:
    try:
        with open(os.fspath(path), "r", encoding="utf-8") as handle:
            return json.load(handle)
    except FileNotFoundError:
        if missing_ok:
            return None
        raise ValueError(f"{label} file does not exist: {path!r}") from None
    except OSError as exc:
        raise ValueError(f"cannot read {label} file {path!r}: {exc}") from exc
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ValueError(
            f"{label} file {path!r} is not valid UTF-8 JSON: {exc}"
        ) from exc


def _validate_max_pages(max_pages: Any) -> int:
    if isinstance(max_pages, bool) or not isinstance(max_pages, int):
        raise ValueError("max_pages must be an integer")
    if not 1 <= max_pages <= MAX_PAGES_PER_LANE:
        raise ValueError(f"max_pages must be between 1 and {MAX_PAGES_PER_LANE}")
    return max_pages


def _validate_page_size(lane_id: str, value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"lane {lane_id!r} 'page_size' must be an integer")
    if not 1 <= value <= MAX_PAGE_SIZE:
        raise ValueError(
            f"lane {lane_id!r} 'page_size' must be between 1 and {MAX_PAGE_SIZE}"
        )
    return value


def _load_config(path: os.PathLike[str] | str) -> list[dict[str, Any]]:
    data = _read_json(path, missing_ok=False, label="radar config")
    if not isinstance(data, dict):
        raise ValueError("radar config must be a JSON object")
    raw_lanes = data.get("lanes")
    if not isinstance(raw_lanes, list) or not raw_lanes:
        raise ValueError("radar config must contain a non-empty 'lanes' list")
    if len(raw_lanes) > MAX_LANES:
        raise ValueError(f"radar config supports at most {MAX_LANES} lanes")

    seen: set[str] = set()
    lanes: list[dict[str, Any]] = []
    for index, raw in enumerate(raw_lanes):
        if not isinstance(raw, dict):
            raise ValueError(f"lane #{index} must be a JSON object")
        lane_id = raw.get("id")
        if not isinstance(lane_id, str) or not lane_id.strip():
            raise ValueError(f"lane #{index} must have a non-empty string 'id'")
        if lane_id in seen:
            raise ValueError(f"duplicate lane id: {lane_id!r}")
        seen.add(lane_id)

        source = raw.get("source")
        if source not in SUPPORTED_SOURCES:
            raise ValueError(
                f"lane {lane_id!r} has unsupported source {source!r}; use one "
                f"of: {', '.join(SUPPORTED_SOURCES)}"
            )

        filters = raw.get("filters", {})
        if filters is None:
            filters = {}
        if not isinstance(filters, dict):
            raise ValueError(f"lane {lane_id!r} 'filters' must be a JSON object")
        for key in filters:
            if not isinstance(key, str) or not key:
                raise ValueError(
                    f"lane {lane_id!r} filter names must be non-empty strings"
                )
            if key in {"offset", "limit"}:
                raise ValueError(
                    f"lane {lane_id!r} filters must not contain {key!r}; "
                    "pagination is controlled by the radar"
                )
            if key == "view":
                raise ValueError(
                    f"lane {lane_id!r} filters must not contain 'view'; the "
                    "radar always persists the compact view"
                )
            if key not in _ALLOWED_FILTERS[source]:
                raise ValueError(
                    f"lane {lane_id!r} has unknown filter {key!r} for source "
                    f"{source!r}; accepted filters: "
                    f"{', '.join(sorted(_ALLOWED_FILTERS[source]))}"
                )

        lanes.append(
            {
                "id": lane_id,
                "source": source,
                "filters": dict(filters),
                "page_size": _validate_page_size(
                    lane_id, raw.get("page_size", DEFAULT_PAGE_SIZE)
                ),
            }
        )
    return lanes


def _require_state_int(value: Any, label: str, minimum: int = 0) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise ValueError(f"{label} must be an integer >= {minimum}")
    return value


def _validate_state_lane(lane_id: str, entry: Any) -> dict[str, Any]:
    if not isinstance(entry, dict):
        raise ValueError(f"radar state lane {lane_id!r} must be an object")
    source = entry.get("source")
    if source not in SUPPORTED_SOURCES:
        raise ValueError(
            f"radar state lane {lane_id!r} has invalid source {source!r}"
        )
    spec = entry.get("spec")
    if (
        not isinstance(spec, dict)
        or spec.get("source") != source
        or not isinstance(spec.get("filters"), dict)
    ):
        raise ValueError(f"radar state lane {lane_id!r} has an invalid 'spec'")
    _validate_page_size(lane_id, spec.get("page_size"))

    _require_state_int(entry.get("offset", 0), f"radar state lane {lane_id!r} offset")
    pages = entry.get("pages")
    if not isinstance(pages, list):
        raise ValueError(
            f"radar state lane {lane_id!r} 'pages' must be a list"
        )
    for index, page in enumerate(pages):
        if not isinstance(page, dict):
            raise ValueError(
                f"radar state lane {lane_id!r} pages[{index}] must be an object"
            )
        _require_state_int(
            page.get("offset", 0),
            f"radar state lane {lane_id!r} pages[{index}].offset",
        )
        rows = page.get("rows")
        if not isinstance(rows, list) or any(
            not isinstance(row, dict) for row in rows
        ):
            raise ValueError(
                f"radar state lane {lane_id!r} pages[{index}].rows must be a "
                "list of objects"
            )
        next_offset = page.get("next_offset")
        if next_offset is not None:
            _require_state_int(
                next_offset,
                f"radar state lane {lane_id!r} pages[{index}].next_offset",
            )

    if entry.get("status", "pending") not in _STATUSES:
        raise ValueError(f"radar state lane {lane_id!r} has an invalid status")
    if not isinstance(entry.get("terminal", False), bool):
        raise ValueError(
            f"radar state lane {lane_id!r} 'terminal' must be a boolean"
        )
    if not isinstance(entry.get("has_more", False), bool):
        raise ValueError(
            f"radar state lane {lane_id!r} 'has_more' must be a boolean"
        )
    next_offset = entry.get("next_offset")
    if next_offset is not None:
        _require_state_int(next_offset, f"radar state lane {lane_id!r} next_offset")
    errors = entry.get("errors", [])
    if not isinstance(errors, list) or any(
        not isinstance(error, dict) for error in errors
    ):
        raise ValueError(
            f"radar state lane {lane_id!r} 'errors' must be a list of objects"
        )
    return dict(entry)


def _load_state(path: os.PathLike[str] | str) -> dict[str, Any]:
    data = _read_json(path, missing_ok=True, label="radar state")
    if data is None:
        return {"version": STATE_VERSION, "lanes": {}}
    if not isinstance(data, dict):
        raise ValueError("radar state must be a JSON object")
    version = data.get("version", STATE_VERSION)
    if version != STATE_VERSION:
        raise ValueError(
            f"unsupported radar state version {version!r}; expected "
            f"{STATE_VERSION}; use a new state file"
        )
    raw_lanes = data.get("lanes", {})
    if raw_lanes is None:
        raw_lanes = {}
    if not isinstance(raw_lanes, dict):
        raise ValueError("radar state 'lanes' must be a JSON object")
    lanes: dict[str, dict[str, Any]] = {}
    for lane_id, entry in raw_lanes.items():
        if not isinstance(lane_id, str) or not lane_id:
            raise ValueError("radar state lane ids must be non-empty strings")
        lanes[lane_id] = _validate_state_lane(lane_id, entry)
    return {"version": STATE_VERSION, "lanes": lanes}


# ---------------------------------------------------------------------------
# State preparation and persistence
# ---------------------------------------------------------------------------


def _lane_spec(lane: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "source": lane["source"],
        "filters": dict(lane["filters"]),
        "page_size": lane["page_size"],
    }


def _canonical_spec(spec: Mapping[str, Any]) -> str:
    return json.dumps(spec, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _new_lane_entry(lane: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "source": lane["source"],
        "spec": _lane_spec(lane),
        "offset": 0,
        "pages": [],
        "status": "pending",
        "terminal": False,
        "has_more": False,
        "next_offset": None,
        "dataset_id": None,
        "stop_reason": None,
        "errors": [],
    }


def _prepare_state(
    lanes: Sequence[Mapping[str, Any]], state: Mapping[str, Any]
) -> dict[str, Any]:
    """Match the state to the configuration without ever resetting progress.

    A different lane set or a different lane specification is a semantic
    change: it raises ``ValueError`` before any write so the caller can use a
    new state file.  Reordering the same lanes is accepted.
    """

    existing = state.get("lanes", {})
    if not existing:
        return {
            "version": STATE_VERSION,
            "lanes": {lane["id"]: _new_lane_entry(lane) for lane in lanes},
        }
    if set(existing) != {lane["id"] for lane in lanes}:
        raise ValueError(
            "radar state lanes do not match the configuration; use a new "
            "state file"
        )
    prepared: dict[str, dict[str, Any]] = {}
    for lane in lanes:
        entry = existing[lane["id"]]
        if _canonical_spec(entry["spec"]) != _canonical_spec(_lane_spec(lane)):
            raise ValueError(
                f"lane {lane['id']!r} configuration differs from the stored "
                "state; use a new state file"
            )
        prepared[lane["id"]] = entry
    return {"version": STATE_VERSION, "lanes": prepared}


def _same_path(left: os.PathLike[str] | str, right: os.PathLike[str] | str) -> bool:
    left_text = os.fspath(left)
    right_text = os.fspath(right)
    try:
        if os.path.samefile(left_text, right_text):
            return True
    except OSError:
        pass

    def normalized(value: str) -> str:
        return os.path.normcase(
            os.path.realpath(os.path.abspath(os.fspath(value)))
        )

    return normalized(left_text) == normalized(right_text)


def _ensure_distinct_paths(
    config_path: os.PathLike[str] | str, state_path: os.PathLike[str] | str
) -> None:
    if _same_path(config_path, state_path):
        raise ValueError(
            "state_path must not refer to config_path; choose a separate "
            "state file"
        )


def _write_state_atomic(
    path: os.PathLike[str] | str, state: Mapping[str, Any]
) -> None:
    target = os.fspath(path)
    directory = os.path.dirname(os.path.abspath(target))
    os.makedirs(directory, exist_ok=True)

    payload = dict(state)
    payload["version"] = STATE_VERSION
    payload["updated_at"] = core._utc_now()

    fd, temporary = tempfile.mkstemp(
        prefix=".radar-state-", suffix=".tmp", dir=directory
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2, sort_keys=True)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, target)
        temporary = ""
    finally:
        if temporary:
            try:
                os.unlink(temporary)
            except OSError:  # pragma: no cover - defensive
                pass


# ---------------------------------------------------------------------------
# Page handling
# ---------------------------------------------------------------------------


class _PageError(Exception):
    """A malformed or failed page that must not be mistaken for data."""

    def __init__(
        self,
        kind: str,
        message: str,
        *,
        dataset_id: str | None = None,
        status: int | None = None,
    ) -> None:
        super().__init__(message)
        self.kind = kind
        self.dataset_id = dataset_id
        self.status = status


def _source_function(source: str) -> Any:
    return getattr(_SOURCE_MODULES[source], _SOURCE_FUNCTIONS[source])


def _project_row(source: str, row: Mapping[str, Any]) -> dict[str, Any]:
    """Keep only public compact fields and a re-validated official anchor."""

    projected = {
        field: row[field]
        for field in _STATE_FIELDS[source]
        if field in row and row[field] is not None
    }
    for url_field in ("urlproceso", "url_proceso"):
        if url_field not in projected:
            continue
        safe_url, _rejected = core._safe_result_url(projected[url_field])
        if safe_url:
            projected[url_field] = safe_url
        else:
            projected.pop(url_field, None)
    return projected


def _parse_page(source: str, result: Any, *, offset: int) -> dict[str, Any]:
    if not isinstance(result, dict):
        raise _PageError(
            "invalid_response", f"{source} returned a non-object response"
        )
    if result.get("ok") is False:
        detail = result.get("error")
        message = (
            detail.get("message") or str(detail)
            if isinstance(detail, dict)
            else str(detail or "source reported ok=false")
        )
        raise _PageError(
            "upstream_error",
            message,
            dataset_id=result.get("dataset_id"),
        )

    items = result.get("items")
    if not isinstance(items, list) or any(
        not isinstance(item, dict) for item in items
    ):
        raise _PageError(
            "invalid_response", f"{source} returned an invalid 'items' list"
        )
    envelope = result.get("envelope")
    if not isinstance(envelope, dict):
        raise _PageError(
            "invalid_envelope", f"{source} response has no object 'envelope'"
        )
    has_more = envelope.get("has_more")
    if not isinstance(has_more, bool):
        raise _PageError(
            "invalid_envelope", f"{source} envelope has an invalid 'has_more'"
        )

    rows = [_project_row(source, item) for item in items]
    retrieved_at = result.get("retrieved_at")
    dataset_id = result.get("dataset_id")
    scan_truncated = bool(envelope.get("scan_truncated", False))
    page: dict[str, Any] = {
        "rows": rows,
        "has_more": has_more,
        "next_offset": None,
        "scan_truncated": scan_truncated,
        "retrieved_at": (
            retrieved_at if isinstance(retrieved_at, str) else core._utc_now()
        ),
        "dataset_id": dataset_id if isinstance(dataset_id, str) else None,
        "error": None,
    }

    next_offset = envelope.get("next_offset")
    expected = offset + len(rows)
    if has_more:
        if isinstance(next_offset, bool) or not isinstance(next_offset, int):
            page["error"] = (
                "invalid_next_offset",
                f"{source} returned has_more=true with a non-integer next_offset",
            )
        elif not rows or next_offset <= offset:
            page["error"] = (
                "invalid_next_offset",
                f"{source} returned has_more=true without progress at offset "
                f"{offset}",
            )
        elif next_offset != expected:
            page["error"] = (
                "invalid_next_offset",
                f"{source} returned next_offset {next_offset}, but offset + "
                f"rows is {expected}; refusing to skip rows",
            )
        else:
            page["next_offset"] = next_offset
    else:
        if next_offset is not None:
            page["error"] = (
                "inconsistent_pagination",
                f"{source} returned has_more=false with next_offset "
                f"{next_offset}",
            )
        elif envelope.get("truncated") is True and not scan_truncated:
            page["error"] = (
                "inconsistent_pagination",
                f"{source} returned truncated=true without has_more or "
                "scan_truncated",
            )
    return page


def _fetch_page(lane: Mapping[str, Any], offset: int) -> Any:
    kwargs = dict(lane["filters"])
    kwargs["limit"] = lane["page_size"]
    kwargs["offset"] = offset
    if lane["source"] in {"processes", "contracts"}:
        kwargs["view"] = "compact"
    return _source_function(lane["source"])(**kwargs)


def _lane_rows(entry: Mapping[str, Any]) -> list[dict[str, Any]]:
    return [
        row
        for page in entry.get("pages", [])
        for row in page.get("rows", [])
    ]


def _record_error(
    entry: dict[str, Any],
    kind: str,
    message: str,
    *,
    dataset_id: str | None = None,
    status: int | None = None,
) -> None:
    error: dict[str, Any] = {"type": kind, "message": str(message)[:1000]}
    if dataset_id is not None:
        error["dataset_id"] = dataset_id
    if status is not None:
        error["status"] = status
    entry["errors"].append(error)
    has_progress = bool(entry.get("offset", 0) or _lane_rows(entry))
    entry["status"] = "partial" if has_progress else "failed"
    entry["stop_reason"] = kind
    entry["terminal"] = False


def _apply_page(
    entry: dict[str, Any],
    source: str,
    page: Mapping[str, Any],
    *,
    offset: int,
    fetched: int,
    max_pages: int,
    pages_total: int,
) -> bool:
    """Mutate one lane with one page result and return whether it must stop."""

    page_record: dict[str, Any] = {
        "offset": offset,
        "rows": page["rows"],
        "next_offset": page["next_offset"],
        "retrieved_at": page["retrieved_at"],
    }
    entry["pages"].append(page_record)
    if page["dataset_id"]:
        entry["dataset_id"] = page["dataset_id"]

    if page["error"] is not None:
        kind, message = page["error"]
        page_record["error"] = kind
        if page["rows"]:
            entry["offset"] = offset + len(page["rows"])
        entry["has_more"] = page["has_more"]
        entry["next_offset"] = None
        entry["terminal"] = True
        entry["status"] = (
            "partial" if entry["offset"] or _lane_rows(entry) else "failed"
        )
        entry["stop_reason"] = kind
        entry["errors"].append({"type": kind, "message": message})
        return True

    entry["has_more"] = page["has_more"]
    entry["next_offset"] = page["next_offset"]
    if page["has_more"]:
        entry["offset"] = page["next_offset"]
        entry["terminal"] = False
        entry["status"] = "partial"
        if fetched >= max_pages:
            entry["stop_reason"] = "page_limit"
            return True
        if pages_total >= MAX_PAGES_PER_RUN:
            entry["stop_reason"] = "run_page_cap"
            return True
        entry["stop_reason"] = None
        return False

    entry["offset"] = offset + len(page["rows"])
    entry["terminal"] = False
    if page["scan_truncated"]:
        entry["status"] = "partial"
        entry["terminal"] = True
        entry["stop_reason"] = "scan_truncated"
        entry["errors"].append(
            {
                "type": "scan_truncated",
                "message": (
                    f"{source} bounded scan could not confirm the end of the "
                    "result set; the terminal page was recorded as partial and "
                    "will not be re-requested"
                ),
            }
        )
        return True
    entry["status"] = "complete"
    entry["stop_reason"] = None
    entry["errors"] = []
    return True


# ---------------------------------------------------------------------------
# Unit counters
# ---------------------------------------------------------------------------


def _unit_key(source: str, row: Mapping[str, Any]) -> str | None:
    if source == "processes":
        value = row.get("id_del_proceso")
        prefix = "process"
    elif source == "contracts":
        value = row.get("id_contrato")
        prefix = "contract"
    else:
        value = row.get("id")
        if value is None or (isinstance(value, str) and not value.strip()):
            identifier = row.get("identificador_unico")
            version = row.get("version_del_paa")
            if identifier is None or version is None:
                return None
            identifier_text = str(identifier).strip()
            version_text = str(version).strip()
            if not identifier_text or not version_text:
                return None
            return f"paa:identificador:{identifier_text}|version:{version_text}"
        prefix = "paa:id"

    if value is None:
        return None
    text = str(value).strip()
    return f"{prefix}:{text}" if text else None


def _row_counters(
    source: str, rows: Sequence[Mapping[str, Any]]
) -> tuple[int, int, int]:
    keys = [_unit_key(source, row) for row in rows]
    keyed = {key for key in keys if key is not None}
    unkeyed = sum(1 for key in keys if key is None)
    unique = len(keyed) + unkeyed
    return len(rows), unique, len(rows) - unique


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------


def run_radar(
    config_path: os.PathLike[str] | str,
    state_path: os.PathLike[str] | str,
    *,
    max_pages: int = 12,
) -> dict[str, Any]:
    """Run or resume a bounded radar sweep and return its JSON summary."""

    _ensure_distinct_paths(config_path, state_path)
    max_pages = _validate_max_pages(max_pages)
    lanes = _load_config(config_path)
    state = _prepare_state(lanes, _load_state(state_path))
    warnings: list[str] = []
    pages_total = 0

    for lane in lanes:
        entry = state["lanes"][lane["id"]]
        if entry.get("status") == "complete" or entry.get("terminal"):
            continue

        entry["errors"] = []
        entry["stop_reason"] = None
        if pages_total >= MAX_PAGES_PER_RUN:
            entry["status"] = "partial"
            entry["stop_reason"] = "run_page_cap"
            _write_state_atomic(state_path, state)
            continue

        fetched = 0
        while fetched < max_pages and pages_total < MAX_PAGES_PER_RUN:
            fetched += 1
            pages_total += 1
            offset = entry["offset"]

            try:
                result = _fetch_page(lane, offset)
                page = _parse_page(lane["source"], result, offset=offset)
            except core.SecopError as exc:
                _record_error(
                    entry,
                    "SecopError",
                    str(exc),
                    dataset_id=getattr(exc, "dataset_id", None),
                    status=getattr(exc, "status", None),
                )
                stop = True
            except ValueError as exc:
                _record_error(entry, "ValueError", str(exc))
                stop = True
            except _PageError as exc:
                _record_error(
                    entry,
                    exc.kind,
                    str(exc),
                    dataset_id=exc.dataset_id,
                    status=exc.status,
                )
                stop = True
            else:
                stop = _apply_page(
                    entry,
                    lane["source"],
                    page,
                    offset=offset,
                    fetched=fetched,
                    max_pages=max_pages,
                    pages_total=pages_total,
                )

            _write_state_atomic(state_path, state)
            if stop:
                break

    return _build_summary(lanes, state, warnings, max_pages)


def _build_summary(
    lanes: Sequence[Mapping[str, Any]],
    state: Mapping[str, Any],
    warnings: list[str],
    max_pages: int,
) -> dict[str, Any]:
    lane_summaries: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    source_order: list[str] = []
    source_stats: dict[str, dict[str, Any]] = {}

    for lane in lanes:
        entry = state["lanes"][lane["id"]]
        rows = _lane_rows(entry)
        count, unique, duplicates = _row_counters(lane["source"], rows)
        lane_errors = [dict(error) for error in entry.get("errors", [])]
        status = entry.get("status", "pending")
        if status not in {"complete", "partial", "failed"}:
            status = "partial"

        retrieved_at = (
            entry["pages"][-1].get("retrieved_at") if entry.get("pages") else None
        )
        dataset_id = entry.get("dataset_id")
        stop_reason = entry.get("stop_reason")
        lane_summary = {
            "id": lane["id"],
            "source": lane["source"],
            "status": status,
            "page_size": lane["page_size"],
            "offset": entry.get("offset", 0),
            "pages": len(entry.get("pages", [])),
            "count": count,
            "unique": unique,
            "duplicates": duplicates,
            "has_more": bool(entry.get("has_more", False)),
            "next_offset": entry.get("next_offset"),
            "terminal": bool(entry.get("terminal", False)),
            "retrieved_at": retrieved_at if isinstance(retrieved_at, str) else None,
            "dataset_id": dataset_id if isinstance(dataset_id, str) else None,
            "stop_reason": stop_reason if isinstance(stop_reason, str) else None,
            "errors": lane_errors,
        }
        lane_summaries.append(lane_summary)
        for error in lane_errors:
            errors.append({"lane": lane["id"], "source": lane["source"], **error})

        if lane["source"] not in source_stats:
            source_stats[lane["source"]] = {
                "source": lane["source"],
                "lanes": [],
                "count": 0,
                "keys": set(),
                "unkeyed": 0,
            }
            source_order.append(lane["source"])
        stats = source_stats[lane["source"]]
        stats["lanes"].append(lane["id"])
        for row in rows:
            stats["count"] += 1
            key = _unit_key(lane["source"], row)
            if key is None:
                stats["unkeyed"] += 1
            else:
                stats["keys"].add(key)

        if entry.get("stop_reason") in {"page_limit", "run_page_cap"}:
            warnings.append(
                f"lane {lane['id']!r} stopped at the "
                f"{entry['stop_reason']} boundary; rerun to continue from "
                f"offset {entry.get('offset', 0)}"
            )

    sources: list[dict[str, Any]] = []
    for source in source_order:
        stats = source_stats[source]
        unique = len(stats["keys"]) + stats["unkeyed"]
        sources.append(
            {
                "source": source,
                "lanes": stats["lanes"],
                "count": stats["count"],
                "unique": unique,
                "duplicates": stats["count"] - unique,
            }
        )

    ok = (
        bool(lane_summaries)
        and all(lane["status"] == "complete" for lane in lane_summaries)
        and not errors
    )
    return {
        "ok": ok,
        "kind": KIND,
        "retrieved_at": core._utc_now(),
        "max_pages": max_pages,
        "lanes": lane_summaries,
        "sources": sources,
        "errors": errors,
        "warnings": warnings,
    }
