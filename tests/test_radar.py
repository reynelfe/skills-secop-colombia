"""Offline coverage for the resumable radar sweep (``secop_colombia.radar``).

Run from the repository root:

    .venv/bin/python -m unittest discover -s tests -p test_radar.py -v
"""

from __future__ import annotations

import contextlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from secop_colombia import core, radar  # noqa: E402

OFFICIAL_URL = (
    "https://community.secop.gov.co/Public/Tendering/OpportunityDetail/"
    "Index?noticeUID=CO1.NTC.1"
)
RETRIEVED_AT = "2026-12-10T00:00:00Z"


def process_item(number: int, **overrides):
    row = {
        "id_del_proceso": f"CO1.REQ.{number}",
        "entidad": "ENTIDAD",
        "precio_base": "1000",
        "urlproceso": OFFICIAL_URL,
        "proveedor_adjudicado": "PRIVATE",
    }
    row.update(overrides)
    return row


def contract_item(number: int, **overrides):
    row = {
        "id_contrato": f"CO1.PCCNTR.{number}",
        "nombre_entidad": "ENTIDAD",
        "valor_del_contrato": "1000",
        "urlproceso": OFFICIAL_URL,
        "proveedor_adjudicado": "PRIVATE",
    }
    row.update(overrides)
    return row


def paa_item(**overrides):
    row = {
        "id": "PAA-ROW-1",
        "identificador_unico": "CO1.APP.1",
        "version_del_paa": 1,
        "annio": 2026,
        "url_proceso": OFFICIAL_URL,
        "nombre_del_contacto": "PRIVATE",
    }
    row.update(overrides)
    return row


def process_result(items, *, offset, has_more, next_offset, truncated=None):
    return {
        "ok": True,
        "dataset_id": "p6dx-8zbt",
        "retrieved_at": RETRIEVED_AT,
        "items": list(items),
        "envelope": {
            "has_more": has_more,
            "next_offset": next_offset,
            "truncated": has_more if truncated is None else truncated,
        },
    }


def contract_result(items, *, offset, has_more, next_offset, truncated=None):
    return {
        "ok": True,
        "dataset_id": "jbjy-vk9h",
        "retrieved_at": RETRIEVED_AT,
        "items": list(items),
        "envelope": {
            "has_more": has_more,
            "next_offset": next_offset,
            "truncated": has_more if truncated is None else truncated,
        },
    }


def paa_result(
    items,
    *,
    offset,
    has_more,
    next_offset,
    scan_truncated=False,
    truncated=None,
):
    return {
        "ok": True,
        "dataset_id": "9sue-ezhx",
        "retrieved_at": RETRIEVED_AT,
        "items": list(items),
        "envelope": {
            "has_more": has_more,
            "next_offset": next_offset,
            "scan_truncated": scan_truncated,
            "truncated": (
                bool(has_more or scan_truncated)
                if truncated is None
                else truncated
            ),
        },
    }


def paged(builder, pages, calls=None):
    """Build a fake source from ``{offset: (items, has_more, next_offset)}``."""

    def source(**kwargs):
        offset = kwargs["offset"]
        if calls is not None:
            calls.append(offset)
        page = pages.get(offset)
        if page is None:
            raise AssertionError(f"unexpected offset {offset}")
        if isinstance(page, BaseException):
            raise page
        items, has_more, next_offset = page
        return builder(
            items,
            offset=offset,
            has_more=has_more,
            next_offset=next_offset,
        )

    return source


def unexpected(**kwargs):
    raise AssertionError(f"source should not be called: {kwargs}")


class RadarTests(unittest.TestCase):
    def setUp(self):
        self._folder = tempfile.TemporaryDirectory()
        self.addCleanup(self._folder.cleanup)
        self.folder = Path(self._folder.name)
        self.state = self.folder / "radar-state.json"

    def write_config(self, lanes, *, name="config.json"):
        path = self.folder / name
        path.write_text(json.dumps({"lanes": lanes}), encoding="utf-8")
        return path

    def read_state(self, path=None):
        target = path or self.state
        return json.loads(target.read_text(encoding="utf-8"))

    def run_with(
        self,
        config,
        *,
        state=None,
        max_pages=12,
        processes=None,
        contracts=None,
        paa=None,
    ):
        target = self.state if state is None else state
        with contextlib.ExitStack() as stack:
            if processes is not None:
                stack.enter_context(
                    mock.patch.object(
                        radar.core, "search_processes", side_effect=processes
                    )
                )
            if contracts is not None:
                stack.enter_context(
                    mock.patch.object(
                        radar.core, "search_contracts", side_effect=contracts
                    )
                )
            if paa is not None:
                stack.enter_context(
                    mock.patch.object(
                        radar.research, "search_paa", side_effect=paa
                    )
                )
            return radar.run_radar(config, target, max_pages=max_pages)

    # -- isolation, resume and counters --------------------------------

    def test_second_page_failure_then_resume_dedupes(self):
        calls = []
        first_pages = {
            0: ([process_item(1), process_item(2)], True, 2),
            2: core.SecopError("page 2 failed", dataset_id="p6dx-8zbt"),
        }
        config = self.write_config(
            [
                {
                    "id": "processes-lane",
                    "source": "processes",
                    "filters": {"text": "exequial"},
                    "page_size": 2,
                },
                {
                    "id": "contracts-lane",
                    "source": "contracts",
                    "filters": {"entity": "ENTIDAD"},
                    "page_size": 2,
                },
            ]
        )
        first = self.run_with(
            config,
            processes=paged(process_result, first_pages, calls),
            contracts=paged(
                contract_result, {0: ([contract_item(10)], False, None)}
            ),
        )

        self.assertFalse(first["ok"])
        lanes = {lane["id"]: lane for lane in first["lanes"]}
        self.assertEqual(lanes["processes-lane"]["status"], "partial")
        self.assertEqual(lanes["processes-lane"]["offset"], 2)
        self.assertEqual(lanes["processes-lane"]["count"], 2)
        self.assertEqual(lanes["processes-lane"]["errors"][0]["type"], "SecopError")
        self.assertEqual(lanes["contracts-lane"]["status"], "complete")

        stored = self.read_state()
        stored_lane = stored["lanes"]["processes-lane"]
        self.assertNotIn("rows", stored_lane)
        self.assertEqual(stored_lane["offset"], 2)
        self.assertEqual(len(stored_lane["pages"]), 1)
        self.assertEqual(len(stored_lane["pages"][0]["rows"]), 2)
        self.assertNotIn(
            "proveedor_adjudicado", stored_lane["pages"][0]["rows"][0]
        )

        resume_calls = []
        resume_pages = {
            2: ([process_item(2), process_item(3)], True, 4),
            4: ([], False, None),
        }
        second = self.run_with(
            config,
            processes=paged(process_result, resume_pages, resume_calls),
            contracts=unexpected,
        )

        self.assertTrue(second["ok"])
        lanes = {lane["id"]: lane for lane in second["lanes"]}
        self.assertEqual(lanes["processes-lane"]["status"], "complete")
        self.assertEqual(lanes["processes-lane"]["count"], 4)
        self.assertEqual(lanes["processes-lane"]["unique"], 3)
        self.assertEqual(lanes["processes-lane"]["duplicates"], 1)
        self.assertEqual(resume_calls, [2, 4])

        sources = {source["source"]: source for source in second["sources"]}
        self.assertEqual(sources["processes"]["count"], 4)
        self.assertEqual(sources["processes"]["unique"], 3)
        self.assertEqual(sources["contracts"]["count"], 1)
        dumped = json.dumps(second, ensure_ascii=False)
        self.assertNotIn("PRIVATE", dumped)
        self.assertNotIn('"items"', dumped)

    def test_failure_before_page_is_failed_and_other_lane_completes(self):
        def broken(**kwargs):
            raise core.SecopError("no pages", dataset_id="p6dx-8zbt")

        config = self.write_config(
            [
                {"id": "broken", "source": "processes", "filters": {}},
                {"id": "healthy", "source": "contracts", "filters": {}},
            ]
        )
        summary = self.run_with(
            config,
            processes=broken,
            contracts=paged(
                contract_result, {0: ([contract_item(1)], False, None)}
            ),
        )

        lanes = {lane["id"]: lane for lane in summary["lanes"]}
        self.assertEqual(lanes["broken"]["status"], "failed")
        self.assertEqual(lanes["healthy"]["status"], "complete")
        self.assertFalse(summary["ok"])

    def test_argument_error_is_captured_per_lane(self):
        def broken(**kwargs):
            raise ValueError("invalid filter")

        config = self.write_config(
            [
                {"id": "broken", "source": "processes", "filters": {}},
                {"id": "healthy", "source": "contracts", "filters": {}},
            ]
        )
        summary = self.run_with(
            config,
            processes=broken,
            contracts=paged(contract_result, {0: ([], False, None)}),
        )

        lanes = {lane["id"]: lane for lane in summary["lanes"]}
        self.assertEqual(lanes["broken"]["status"], "failed")
        self.assertEqual(lanes["broken"]["errors"][0]["type"], "ValueError")
        self.assertEqual(lanes["healthy"]["status"], "complete")

    # -- checkpoints and page budgets ----------------------------------

    def test_checkpoint_exists_when_the_next_page_starts(self):
        observed = {}

        def processes(**kwargs):
            if kwargs["offset"] == 0:
                return process_result(
                    [process_item(1), process_item(2)],
                    offset=0,
                    has_more=True,
                    next_offset=2,
                )
            stored = self.read_state()["lanes"]["lane"]
            observed["offset"] = stored["offset"]
            observed["pages"] = len(stored["pages"])
            observed["rows"] = len(stored["pages"][0]["rows"])
            raise core.SecopError("page 2 failed", dataset_id="p6dx-8zbt")

        config = self.write_config(
            [
                {
                    "id": "lane",
                    "source": "processes",
                    "filters": {},
                    "page_size": 2,
                }
            ]
        )
        summary = self.run_with(config, processes=processes, max_pages=5)

        self.assertEqual(observed, {"offset": 2, "pages": 1, "rows": 2})
        self.assertFalse(summary["ok"])
        self.assertEqual(list(self.folder.glob(".radar-state-*")), [])

    def test_page_limit_then_resume_advances(self):
        calls = []
        pages = {
            0: ([process_item(1), process_item(2)], True, 2),
            2: ([process_item(3)], False, None),
        }
        config = self.write_config(
            [
                {
                    "id": "lane",
                    "source": "processes",
                    "filters": {},
                    "page_size": 2,
                }
            ]
        )
        first = self.run_with(
            config, processes=paged(process_result, pages, calls), max_pages=1
        )
        second = self.run_with(
            config, processes=paged(process_result, pages, calls), max_pages=5
        )

        self.assertFalse(first["ok"])
        self.assertEqual(first["lanes"][0]["status"], "partial")
        self.assertEqual(first["lanes"][0]["stop_reason"], "page_limit")
        self.assertEqual(first["lanes"][0]["offset"], 2)
        self.assertTrue(second["ok"])
        self.assertEqual(second["lanes"][0]["count"], 3)
        self.assertEqual(calls, [0, 2])

    def test_max_pages_is_per_lane_per_call(self):
        def page(**kwargs):
            return process_result(
                [process_item(1)],
                offset=kwargs["offset"],
                has_more=True,
                next_offset=kwargs["offset"] + 1,
            )

        config = self.write_config(
            [
                {"id": "a", "source": "processes", "filters": {}},
                {"id": "b", "source": "processes", "filters": {}},
            ]
        )
        summary = self.run_with(config, processes=page, max_pages=1)

        self.assertFalse(summary["ok"])
        self.assertEqual([lane["pages"] for lane in summary["lanes"]], [1, 1])
        self.assertEqual(
            [lane["status"] for lane in summary["lanes"]],
            ["partial", "partial"],
        )

    # -- PAA -----------------------------------------------------------

    def test_paa_scan_truncated_is_terminal_and_not_repeated(self):
        calls = []

        def paa(**kwargs):
            calls.append(kwargs["offset"])
            return paa_result(
                [paa_item()],
                offset=kwargs["offset"],
                has_more=False,
                next_offset=None,
                scan_truncated=True,
            )

        config = self.write_config(
            [
                {
                    "id": "paa-lane",
                    "source": "paa",
                    "filters": {"year": 2026, "text": "exequial"},
                    "page_size": 10,
                }
            ]
        )
        first = self.run_with(config, paa=paa, max_pages=5)
        second = self.run_with(config, paa=paa, max_pages=5)

        self.assertEqual(calls, [0])
        for summary in (first, second):
            lane = summary["lanes"][0]
            self.assertFalse(summary["ok"])
            self.assertEqual(lane["status"], "partial")
            self.assertTrue(lane["terminal"])
            self.assertEqual(lane["stop_reason"], "scan_truncated")
            self.assertEqual(lane["errors"][0]["type"], "scan_truncated")
        self.assertTrue(self.read_state()["lanes"]["paa-lane"]["terminal"])

    def test_paa_versions_are_distinct_and_contacts_are_removed(self):
        def paa(**kwargs):
            if kwargs["offset"] == 0:
                return paa_result(
                    [
                        paa_item(id=None, version_del_paa=1),
                        paa_item(id=None, version_del_paa=2),
                    ],
                    offset=0,
                    has_more=True,
                    next_offset=2,
                )
            return paa_result(
                [paa_item(id=None, version_del_paa=1)],
                offset=2,
                has_more=False,
                next_offset=None,
            )

        config = self.write_config(
            [
                {
                    "id": "paa-lane",
                    "source": "paa",
                    "filters": {"year": 2026},
                    "page_size": 2,
                }
            ]
        )
        summary = self.run_with(config, paa=paa, max_pages=5)

        self.assertTrue(summary["ok"])
        lane = summary["lanes"][0]
        self.assertEqual(lane["count"], 3)
        self.assertEqual(lane["unique"], 2)
        self.assertEqual(lane["duplicates"], 1)
        stored_rows = self.read_state()["lanes"]["paa-lane"]["pages"][0]["rows"]
        self.assertNotIn("nombre_del_contacto", stored_rows[0])

    # -- pagination invariants ----------------------------------------

    def test_pagination_must_match_offset_plus_rows(self):
        cases = {
            "non_progressive": (True, 0, None, "invalid_next_offset"),
            "skip": (True, 2, None, "invalid_next_offset"),
            "terminal_with_next": (False, 1, None, "inconsistent_pagination"),
            "truncated_without_signal": (
                False,
                None,
                True,
                "inconsistent_pagination",
            ),
        }
        for name, (has_more, next_offset, truncated, expected) in cases.items():
            with self.subTest(case=name):
                calls = []

                def source(**kwargs):
                    calls.append(kwargs["offset"])
                    return process_result(
                        [process_item(1)],
                        offset=0,
                        has_more=has_more,
                        next_offset=next_offset,
                        truncated=truncated,
                    )

                config = self.write_config(
                    [{"id": "lane", "source": "processes", "filters": {}}],
                    name=f"{name}.json",
                )
                state = self.folder / f"{name}.state.json"
                first = self.run_with(
                    config, state=state, processes=source, max_pages=5
                )
                second = self.run_with(
                    config, state=state, processes=source, max_pages=5
                )

                self.assertEqual(calls, [0])
                for summary in (first, second):
                    lane = summary["lanes"][0]
                    self.assertNotEqual(lane["status"], "complete")
                    self.assertTrue(lane["terminal"])
                    self.assertEqual(lane["errors"][0]["type"], expected)
                    self.assertEqual(lane["count"], 1)

    # -- configuration/state validation and semantic changes -----------

    def test_invalid_config_or_state_raises_without_writing(self):
        invalid_lanes = {
            "offset": [{"id": "a", "source": "processes", "filters": {"offset": 1}}],
            "limit": [{"id": "a", "source": "processes", "filters": {"limit": 1}}],
            "view": [{"id": "a", "source": "processes", "filters": {"view": "full"}}],
            "unknown_filter": [
                {"id": "a", "source": "processes", "filters": {"bogus": "x"}}
            ],
            "source": [{"id": "a", "source": "other", "filters": {}}],
            "duplicate": [
                {"id": "a", "source": "processes", "filters": {}},
                {"id": "a", "source": "contracts", "filters": {}},
            ],
            "page_size": [
                {"id": "a", "source": "processes", "filters": {}, "page_size": 0}
            ],
            "empty": [],
        }
        for name, lanes in invalid_lanes.items():
            with self.subTest(case=name):
                config = self.write_config(lanes, name=f"{name}.json")
                state = self.folder / f"{name}.state.json"
                with self.assertRaises(ValueError):
                    self.run_with(config, state=state)
                self.assertFalse(state.exists())

        broken_json = self.folder / "broken.json"
        broken_json.write_text("{not json", encoding="utf-8")
        with self.assertRaises(ValueError):
            radar.run_radar(broken_json, self.folder / "broken.state.json")

        valid = self.write_config(
            [{"id": "a", "source": "processes", "filters": {}}],
            name="valid.json",
        )
        for bad_max_pages in (0, -1, True, "3", 1.5, radar.MAX_PAGES_PER_LANE + 1):
            with self.subTest(max_pages=bad_max_pages):
                with self.assertRaises(ValueError):
                    radar.run_radar(
                        valid,
                        self.folder / f"max-{bad_max_pages}.state.json",
                        max_pages=bad_max_pages,
                    )

        self.state.write_text("{not json", encoding="utf-8")
        with self.assertRaises(ValueError):
            radar.run_radar(valid, self.state)

        old_state = {
            "version": 1,
            "lanes": {},
        }
        self.state.write_bytes(json.dumps(old_state).encode("utf-8"))
        original = self.state.read_bytes()
        with self.assertRaises(ValueError):
            radar.run_radar(valid, self.state)
        self.assertEqual(self.state.read_bytes(), original)

        bad_entry = {
            "version": radar.STATE_VERSION,
            "lanes": {
                "a": {
                    "source": "processes",
                    "spec": {
                        "source": "processes",
                        "filters": {},
                        "page_size": 100,
                    },
                    "offset": "zero",
                    "pages": [],
                }
            },
        }
        self.state.write_text(json.dumps(bad_entry), encoding="utf-8")
        with self.assertRaises(ValueError):
            radar.run_radar(valid, self.state)

    def test_changed_specification_rejects_and_preserves_state(self):
        lane_a = {
            "id": "a",
            "source": "processes",
            "filters": {"text": "one"},
        }
        lane_b = {"id": "b", "source": "contracts", "filters": {}}
        config = self.write_config([lane_a, lane_b])
        self.run_with(
            config,
            processes=paged(process_result, {0: ([], False, None)}),
            contracts=paged(contract_result, {0: ([], False, None)}),
        )
        original = self.state.read_bytes()

        variants = {
            "filter": [dict(lane_a, filters={"text": "two"}), lane_b],
            "page_size": [dict(lane_a, page_size=50), lane_b],
            "added": [lane_a, lane_b, {"id": "c", "source": "paa", "filters": {"year": 2026}}],
            "removed": [lane_a],
        }
        for name, lanes in variants.items():
            with self.subTest(case=name):
                changed = self.write_config(lanes, name=f"{name}.json")
                with self.assertRaises(ValueError):
                    self.run_with(
                        changed,
                        processes=unexpected,
                        contracts=unexpected,
                        paa=unexpected,
                    )
                self.assertEqual(self.state.read_bytes(), original)

        reordered = self.write_config([lane_b, lane_a], name="reordered.json")
        summary = self.run_with(
            reordered, processes=unexpected, contracts=unexpected
        )
        self.assertTrue(summary["ok"])
        self.assertEqual([lane["id"] for lane in summary["lanes"]], ["b", "a"])
        self.assertEqual(self.state.read_bytes(), original)

    def test_state_path_must_not_alias_config(self):
        config = self.write_config(
            [{"id": "a", "source": "processes", "filters": {}}]
        )
        original = config.read_bytes()

        with self.assertRaises(ValueError):
            radar.run_radar(config, config)
        self.assertEqual(config.read_bytes(), original)

        nested = self.folder / "nested"
        nested.mkdir()
        alias = nested / ".." / "config.json"
        with self.assertRaises(ValueError):
            radar.run_radar(config, alias)
        self.assertEqual(config.read_bytes(), original)

        symlink = self.folder / "state-link.json"
        os.symlink(config, symlink)
        with self.assertRaises(ValueError):
            radar.run_radar(config, symlink)
        self.assertEqual(config.read_bytes(), original)
        self.assertTrue(os.path.islink(symlink))

        hardlink = self.folder / "state-hard.json"
        os.link(config, hardlink)
        with self.assertRaises(ValueError):
            radar.run_radar(config, hardlink)
        self.assertEqual(config.read_bytes(), original)

    def test_page_size_defaults_and_compact_view(self):
        calls = []

        def processes(**kwargs):
            calls.append(kwargs)
            return process_result(
                [], offset=0, has_more=False, next_offset=None
            )

        config = self.write_config(
            [{"id": "lane", "source": "processes", "filters": {}}]
        )
        summary = self.run_with(config, processes=processes)

        self.assertTrue(summary["ok"])
        self.assertEqual(calls[0]["limit"], radar.DEFAULT_PAGE_SIZE)
        self.assertEqual(calls[0]["view"], "compact")
        self.assertEqual(summary["lanes"][0]["page_size"], 100)


if __name__ == "__main__":
    unittest.main()
