"""Focused interface tests for the SECOP Colombia CLI, HTTP API and MCP server.

These tests use a deterministic fake core.  They never touch SECOP, the network,
or the real core module.  The MCP tests run only when the optional official SDK
is importable.
"""

from __future__ import annotations

import asyncio
import contextlib
import http.client
import io
import json
import os
import pathlib
import socket
import subprocess
import sys
import threading
import types
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from secop_colombia import api as api_mod  # noqa: E402
from secop_colombia import cli as cli_mod  # noqa: E402
from secop_colombia import mcp_server as mcp_mod  # noqa: E402


class FakeSecopError(Exception):
    """Stand-in for the core's custom upstream error."""


class FakeCore:
    """Deterministic, side-effect-free implementation of the core interface."""

    SecopError = FakeSecopError

    def __init__(self) -> None:
        self.calls: list[tuple[str, dict]] = []

    def _record(self, name: str, params: dict) -> dict:
        self.calls.append((name, params))
        return {"tool": name, "params": params}

    def search_processes(
        self,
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
    ) -> dict:
        return self._record(
            "search_processes",
            {
                "text": text,
                "text_scope": text_scope,
                "entity": entity,
                "nit": nit,
                "department": department,
                "municipality": municipality,
                "unspsc": unspsc,
                "unspsc_scope": unspsc_scope,
                "modality": modality,
                "status": status,
                "min_value": min_value,
                "max_value": max_value,
                "view": view,
                "since": since,
                "until": until,
                "limit": limit,
                "offset": offset,
            },
        )

    def get_process(
        self, reference: str, *, nit: str = "", limit: int = 30
    ) -> dict:
        return self._record(
            "get_process",
            {"reference": reference, "nit": nit, "limit": limit},
        )

    def search_contracts(
        self,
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
    ) -> dict:
        return self._record(
            "search_contracts",
            {
                "process_id": process_id,
                "contract_id": contract_id,
                "entity": entity,
                "nit": nit,
                "department": department,
                "municipality": municipality,
                "unspsc": unspsc,
                "modality": modality,
                "status": status,
                "min_value": min_value,
                "max_value": max_value,
                "view": view,
                "limit": limit,
                "offset": offset,
            },
        )

    def sources(self) -> dict:
        return self._record("sources", {})


class FakeResearch:
    """Deterministic, side-effect-free implementation of the research interface."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, dict]] = []

    def _record(self, name: str, params: dict) -> dict:
        self.calls.append((name, params))
        return {"tool": name, "params": params}

    def search_paa(
        self,
        *,
        text: str = "",
        entity: str = "",
        nit: str = "",
        year: int | None = None,
        unspsc: str = "",
        limit: int = 20,
        offset: int = 0,
    ) -> dict:
        return self._record(
            "search_paa",
            {
                "text": text,
                "entity": entity,
                "nit": nit,
                "year": year,
                "unspsc": unspsc,
                "limit": limit,
                "offset": offset,
            },
        )

    def get_contract_history(self, contract_id: str, *, limit: int = 10) -> dict:
        return self._record(
            "get_contract_history",
            {"contract_id": contract_id, "limit": limit},
        )


# Focused fixture shared by the CLI, API and MCP partial-failure tests: the
# base source failed, but complementary sources were still preserved.
PAA_YEAR_MIN = 2000
PAA_YEAR_MAX = 2100
PARTIAL_HISTORY_PAYLOAD = {
    "ok": False,
    "error": {
        "type": "upstream",
        "message": "base contract source failed",
    },
    "contract_id": "CO1.PCCNTR.8720065",
    "history": [],
    "sources": [
        {"key": "base", "ok": False, "rows": []},
        {
            "key": "complementary",
            "ok": True,
            "rows": [{"id": "C-1", "value": "1000"}],
        },
    ],
    "notes": ["complementary sources are preserved"],
}


class FakeCoreMixin(unittest.TestCase):
    def setUp(self) -> None:
        super().setUp()
        self.fake = FakeCore()
        patcher = mock.patch.object(cli_mod, "_core", self.fake)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.fake_research = FakeResearch()
        patcher = mock.patch.object(cli_mod, "_research", self.fake_research)
        patcher.start()
        self.addCleanup(patcher.stop)


class CoreResolutionTests(unittest.TestCase):
    def test_get_core_imports_only_dot_core(self) -> None:
        module = mock.Mock()
        with mock.patch.object(
            cli_mod.importlib, "import_module", return_value=module
        ) as importer:
            with mock.patch.object(cli_mod, "_core", None):
                self.assertIs(cli_mod.get_core(), module)
        importer.assert_called_once_with("secop_colombia.core")

    def test_get_core_rejects_incomplete_module(self) -> None:
        module = types.SimpleNamespace(sources=lambda: {})
        with mock.patch.object(
            cli_mod.importlib, "import_module", return_value=module
        ):
            with mock.patch.object(cli_mod, "_core", None):
                with self.assertRaises(cli_mod.CoreUnavailableError):
                    cli_mod.get_core()

    def test_get_research_imports_only_dot_research(self) -> None:
        module = mock.Mock()
        with mock.patch.object(
            cli_mod.importlib, "import_module", return_value=module
        ) as importer:
            with mock.patch.object(cli_mod, "_research", None):
                self.assertIs(cli_mod.get_research(), module)
        importer.assert_called_once_with("secop_colombia.research")

    def test_get_research_rejects_incomplete_module(self) -> None:
        module = types.SimpleNamespace(search_paa=lambda **kwargs: {})
        with mock.patch.object(
            cli_mod.importlib, "import_module", return_value=module
        ):
            with mock.patch.object(cli_mod, "_research", None):
                with self.assertRaises(cli_mod.ResearchUnavailableError):
                    cli_mod.get_research()

    def test_is_secop_error_does_not_match_by_class_name(self) -> None:
        duck = type("SecopError", (Exception,), {})
        self.assertFalse(cli_mod.is_secop_error(duck("x"), core=object()))

    def test_is_secop_error_matches_core_class(self) -> None:
        class RealSecopError(Exception):
            pass

        core = types.SimpleNamespace(SecopError=RealSecopError)
        self.assertTrue(
            cli_mod.is_secop_error(RealSecopError("x"), core=core)
        )


class CliTests(FakeCoreMixin):
    def run_cli(self, *args: str) -> tuple[int, str]:
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            code = cli_mod.main(list(args))
        return code, stdout.getvalue()

    def test_search_forwards_all_filters(self) -> None:
        code, out = self.run_cli(
            "search",
            "--text",
            "hospital",
            "--entity",
            "Alcaldía de Cali",
            "--nit",
            "900123456",
            "--department",
            "Valle del Cauca",
            "--since",
            "2024-01-01",
            "--until",
            "2024-12-31",
            "--limit",
            "7",
            "--offset",
            "3",
        )
        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertEqual(payload["tool"], "search_processes")
        self.assertEqual(
            payload["params"],
            {
                "text": "hospital",
                "text_scope": "any",
                "entity": "Alcaldía de Cali",
                "nit": "900123456",
                "department": "Valle del Cauca",
                "municipality": "",
                "unspsc": "",
                "unspsc_scope": "principal",
                "modality": "",
                "status": "",
                "min_value": "",
                "max_value": "",
                "view": "full",
                "since": "2024-01-01",
                "until": "2024-12-31",
                "limit": 7,
                "offset": 3,
            },
        )

    def test_search_forwards_extended_filters_as_strings(self) -> None:
        code, out = self.run_cli(
            "search",
            "--municipality",
            "Santiago de Cali",
            "--unspsc",
            "85100000",
            "--modality",
            "Licitación pública",
            "--status",
            "En ejecución",
            "--min-value",
            "1.000.000",
            "--max-value",
            "9.999.999,50",
            "--view",
            "compact",
        )
        self.assertEqual(code, 0)
        params = json.loads(out)["params"]
        self.assertEqual(params["municipality"], "Santiago de Cali")
        self.assertEqual(params["unspsc"], "85100000")
        self.assertEqual(params["modality"], "Licitación pública")
        self.assertEqual(params["status"], "En ejecución")
        self.assertEqual(params["min_value"], "1.000.000")
        self.assertEqual(params["max_value"], "9.999.999,50")
        self.assertEqual(params["view"], "compact")
        for name in ("municipality", "unspsc", "modality", "status", "min_value", "max_value", "view"):
            self.assertIsInstance(params[name], str)

    def test_search_forwards_text_and_unspsc_scopes(self) -> None:
        code, out = self.run_cli(
            "search",
            "--text",
            "aseo",
            "--text-scope",
            "title",
            "--unspsc",
            "48131501",
            "--unspsc-scope",
            "any",
        )
        self.assertEqual(code, 0)
        params = json.loads(out)["params"]
        self.assertEqual(params["text"], "aseo")
        self.assertEqual(params["text_scope"], "title")
        self.assertEqual(params["unspsc"], "48131501")
        self.assertEqual(params["unspsc_scope"], "any")

    def test_invalid_view_is_usage_error(self) -> None:
        for command in (("search",), ("contracts",)):
            with self.subTest(command=command):
                code, out = self.run_cli(*command, "--view", "summary")
                self.assertEqual(code, 2)
                self.assertFalse(json.loads(out)["ok"])

    def test_search_defaults(self) -> None:
        code, out = self.run_cli("search")
        self.assertEqual(code, 0)
        params = json.loads(out)["params"]
        self.assertEqual(params["limit"], 20)
        self.assertEqual(params["offset"], 0)
        self.assertEqual(params["text"], "")
        self.assertEqual(params["view"], "full")
        self.assertEqual(params["min_value"], "")

    def test_process_uses_positional_reference(self) -> None:
        code, out = self.run_cli(
            "process", "SDS-SASI-007-2026", "--nit", "890201222", "--limit", "5"
        )
        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertEqual(payload["tool"], "get_process")
        self.assertEqual(
            payload["params"],
            {"reference": "SDS-SASI-007-2026", "nit": "890201222", "limit": 5},
        )

    def test_contracts(self) -> None:
        code, out = self.run_cli(
            "contracts",
            "--process-id",
            "P-1",
            "--contract-id",
            "C-9",
            "--entity",
            "SENA",
            "--nit",
            "899999034",
            "--limit",
            "4",
            "--offset",
            "2",
        )
        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertEqual(payload["tool"], "search_contracts")
        self.assertEqual(payload["params"]["contract_id"], "C-9")
        self.assertEqual(payload["params"]["offset"], 2)

    def test_contracts_forward_extended_filters(self) -> None:
        code, out = self.run_cli(
            "contracts",
            "--department",
            "Antioquia",
            "--municipality",
            "Medellín",
            "--unspsc",
            "80111600",
            "--modality",
            "Contratación directa",
            "--status",
            "Celebrado",
            "--min-value",
            "500.000",
            "--max-value",
            "5.000.000",
            "--view",
            "compact",
        )
        self.assertEqual(code, 0)
        params = json.loads(out)["params"]
        self.assertEqual(params["department"], "Antioquia")
        self.assertEqual(params["municipality"], "Medellín")
        self.assertEqual(params["unspsc"], "80111600")
        self.assertEqual(params["modality"], "Contratación directa")
        self.assertEqual(params["status"], "Celebrado")
        self.assertEqual(params["min_value"], "500.000")
        self.assertEqual(params["max_value"], "5.000.000")
        self.assertEqual(params["view"], "compact")

    def test_paa_defaults(self) -> None:
        code, out = self.run_cli("paa")
        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertEqual(payload["tool"], "search_paa")
        self.assertEqual(
            payload["params"],
            {
                "text": "",
                "entity": "",
                "nit": "",
                "year": None,
                "unspsc": "",
                "limit": 20,
                "offset": 0,
            },
        )
        self.assertEqual(self.fake_research.calls, [("search_paa", payload["params"])])

    def test_paa_forwards_filters(self) -> None:
        code, out = self.run_cli(
            "paa",
            "--text",
            "salud",
            "--entity",
            "Alcaldía de Cali",
            "--nit",
            "890399011",
            "--year",
            "2026",
            "--unspsc",
            "85100000",
            "--limit",
            "5",
            "--offset",
            "2",
        )
        self.assertEqual(code, 0)
        params = json.loads(out)["params"]
        self.assertEqual(params["entity"], "Alcaldía de Cali")
        self.assertEqual(params["year"], 2026)
        self.assertIsInstance(params["year"], int)
        self.assertEqual(params["limit"], 5)
        self.assertEqual(params["offset"], 2)

    def test_paa_year_bounds_are_accepted(self) -> None:
        for year in (PAA_YEAR_MIN, PAA_YEAR_MAX):
            with self.subTest(year=year):
                code, out = self.run_cli("paa", "--year", str(year))
                self.assertEqual(code, 0)
                params = json.loads(out)["params"]
                self.assertEqual(params["year"], year)
                self.assertIsInstance(params["year"], int)

    def test_paa_invalid_year_is_usage_error(self) -> None:
        for year in ("abc", "1900", "1999", "2101", "-1"):
            with self.subTest(year=year):
                code, out = self.run_cli("paa", "--year", year)
                self.assertEqual(code, 2)
                self.assertFalse(json.loads(out)["ok"])

    def test_contract_history_default_limit(self) -> None:
        code, out = self.run_cli("history", "CO1.PCCNTR.8720065")
        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertEqual(payload["tool"], "get_contract_history")
        self.assertEqual(
            payload["params"],
            {"contract_id": "CO1.PCCNTR.8720065", "limit": 10},
        )

    def test_contract_history_limit_cap(self) -> None:
        code, out = self.run_cli(
            "history", "CO1.PCCNTR.8720065", "--limit", "30"
        )
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["params"]["limit"], 30)

        code, out = self.run_cli(
            "history", "CO1.PCCNTR.8720065", "--limit", "31"
        )
        self.assertEqual(code, 2)
        self.assertFalse(json.loads(out)["ok"])

    def test_contract_history_requires_contract_id(self) -> None:
        code, out = self.run_cli("history")
        self.assertEqual(code, 2)
        self.assertFalse(json.loads(out)["ok"])

    def test_contract_history_partial_failure_preserves_payload(self) -> None:
        self.fake_research.get_contract_history = mock.Mock(
            return_value=PARTIAL_HISTORY_PAYLOAD
        )
        code, out = self.run_cli("history", "CO1.PCCNTR.8720065")
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out), PARTIAL_HISTORY_PAYLOAD)

    def test_paa_unavailable_research_is_internal_error(self) -> None:
        with mock.patch.object(cli_mod, "_research", None):
            with mock.patch.object(
                cli_mod.importlib,
                "import_module",
                side_effect=ImportError("no research"),
            ):
                code, out = self.run_cli("paa", "--text", "salud")
        self.assertEqual(code, 1)
        payload = json.loads(out)
        self.assertEqual(payload["error"]["type"], "internal")
        self.assertIn("research", payload["error"]["message"])

    def test_research_value_error_is_invalid(self) -> None:
        self.fake_research.search_paa = mock.Mock(
            side_effect=ValueError("bad year")
        )
        code, out = self.run_cli("paa", "--year", "2026")
        self.assertEqual(code, 2)
        payload = json.loads(out)
        self.assertEqual(payload["error"]["type"], "invalid")
        self.assertIn("bad year", payload["error"]["message"])

    def test_research_upstream_error_is_reported(self) -> None:
        self.fake_research.get_contract_history = mock.Mock(
            side_effect=FakeSecopError("history source down")
        )
        code, out = self.run_cli("history", "CO1.PCCNTR.8720065")
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out)["error"]["type"], "upstream")

    def test_sources(self) -> None:
        code, out = self.run_cli("sources")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["tool"], "sources")
        self.assertEqual(self.fake.calls, [("sources", {})])

    def test_invalid_limit_is_json_error(self) -> None:
        code, out = self.run_cli("search", "--limit", "0")
        self.assertEqual(code, 2)
        payload = json.loads(out)
        self.assertFalse(payload["ok"])
        self.assertEqual(payload["error"]["type"], "usage")

    def test_limit_above_max_is_json_error(self) -> None:
        code, out = self.run_cli("search", "--limit", "101")
        self.assertEqual(code, 2)
        self.assertFalse(json.loads(out)["ok"])

    def test_detail_limit_above_max_is_json_error(self) -> None:
        code, out = self.run_cli("process", "CO1.NTC.11310885", "--limit", "201")
        self.assertEqual(code, 2)
        self.assertFalse(json.loads(out)["ok"])

    def test_offset_above_max_is_json_error(self) -> None:
        code, out = self.run_cli("search", "--offset", "1000001")
        self.assertEqual(code, 2)
        self.assertFalse(json.loads(out)["ok"])

    def test_negative_offset_is_json_error(self) -> None:
        code, out = self.run_cli("search", "--offset", "-1")
        self.assertEqual(code, 2)
        self.assertFalse(json.loads(out)["ok"])

    def test_help_uses_valid_examples_and_iso_dates(self) -> None:
        code, out = self.run_cli("--help")
        self.assertEqual(code, 0)
        self.assertNotIn("CO1.PCCNTR-123", out)
        self.assertNotIn("--contract-id 12345", out)
        self.assertIn("SDS-SASI-007-2026", out)
        self.assertIn("CO1.PCCNTR.8720065", out)
        self.assertIn("YYYY-MM-DD", out)

    def test_unknown_option_is_json_error(self) -> None:
        code, out = self.run_cli("search", "--bogus")
        self.assertEqual(code, 2)
        self.assertFalse(json.loads(out)["ok"])

    def test_process_requires_reference(self) -> None:
        code, out = self.run_cli("process")
        self.assertEqual(code, 2)
        self.assertFalse(json.loads(out)["ok"])

    def test_core_value_error_is_invalid(self) -> None:
        self.fake.search_processes = mock.Mock(side_effect=ValueError("bad filter"))
        code, out = self.run_cli("search", "--text", "x")
        self.assertEqual(code, 2)
        payload = json.loads(out)
        self.assertEqual(payload["error"]["type"], "invalid")
        self.assertIn("bad filter", payload["error"]["message"])

    def test_core_upstream_error_is_reported(self) -> None:
        self.fake.search_processes = mock.Mock(
            side_effect=FakeSecopError("source down")
        )
        code, out = self.run_cli("search", "--text", "x")
        self.assertEqual(code, 1)
        payload = json.loads(out)
        self.assertEqual(payload["error"]["type"], "upstream")

    def test_utf8_output_is_not_escaped(self) -> None:
        code, out = self.run_cli("search", "--text", "ñandú")
        self.assertEqual(code, 0)
        self.assertIn("ñandú", out)
        self.assertNotIn("\\u00f1", out)


class ApiTests(FakeCoreMixin):
    def setUp(self) -> None:
        super().setUp()
        self.server = api_mod.create_server("127.0.0.1", 0)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(
            target=self.server.serve_forever,
            kwargs={"poll_interval": 0.02},
            daemon=True,
        )
        self.thread.start()
        self.addCleanup(self._stop_server)

    def _stop_server(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)

    def request(
        self,
        path: str,
        method: str = "GET",
        *,
        host: str | None = None,
        origin: str | None = None,
        send_host: bool = True,
    ) -> tuple[int, dict[str, str], bytes]:
        connection = http.client.HTTPConnection(
            "127.0.0.1", self.port, timeout=5
        )
        try:
            connection.putrequest(
                method,
                path,
                skip_host=not send_host or host is not None,
                skip_accept_encoding=True,
            )
            if send_host and host is not None:
                connection.putheader("Host", host)
            if origin is not None:
                connection.putheader("Origin", origin)
            connection.putheader("Connection", "close")
            connection.endheaders()
            response = connection.getresponse()
            body = response.read()
            headers = {key.lower(): value for key, value in response.getheaders()}
            return response.status, headers, body
        finally:
            connection.close()

    def raw_request(self, payload: bytes) -> tuple[int, dict]:
        with socket.create_connection(("127.0.0.1", self.port), timeout=5) as sock:
            sock.sendall(payload)
            chunks = []
            while True:
                chunk = sock.recv(4096)
                if not chunk:
                    break
                chunks.append(chunk)
        raw = b"".join(chunks)
        head, _, body = raw.partition(b"\r\n\r\n")
        status = int(head.split(b" ", 2)[1])
        return status, json.loads(body.decode("utf-8"))

    def request_json(self, path: str, method: str = "GET", **kwargs):
        status, headers, body = self.request(path, method, **kwargs)
        self.assertIn("application/json", headers.get("content-type", ""))
        self.assertIn("charset=utf-8", headers.get("content-type", "").lower())
        return status, headers, json.loads(body.decode("utf-8"))

    def test_health(self) -> None:
        status, _, payload = self.request_json("/health")
        self.assertEqual(status, 200)
        self.assertEqual(payload["status"], "ok")

    def test_sources(self) -> None:
        status, _, payload = self.request_json("/sources")
        self.assertEqual(status, 200)
        self.assertEqual(payload["tool"], "sources")

    def test_search_processes_coerces_and_forwards(self) -> None:
        status, _, payload = self.request_json(
            "/processes?text=Salud%20P%C3%BAblica&entity=Alcaldia"
            "&nit=900&department=Cundinamarca&since=2024-01-01"
            "&until=2024-12-31&limit=5&offset=2"
        )
        self.assertEqual(status, 200)
        self.assertEqual(payload["tool"], "search_processes")
        params = payload["params"]
        self.assertEqual(params["text"], "Salud Pública")
        self.assertEqual(params["limit"], 5)
        self.assertEqual(params["offset"], 2)
        self.assertIsInstance(params["limit"], int)

    def test_search_processes_defaults(self) -> None:
        status, _, payload = self.request_json("/processes?text=")
        self.assertEqual(status, 200)
        params = payload["params"]
        self.assertEqual(params["text"], "")
        self.assertEqual(params["limit"], 20)
        self.assertEqual(params["offset"], 0)

    def test_duplicate_query_parameter_is_rejected(self) -> None:
        status, _, payload = self.request_json("/processes?text=a&text=b")
        self.assertEqual(status, 400)
        self.assertEqual(payload["error"]["type"], "invalid_query")

    def test_unknown_query_parameter_is_rejected(self) -> None:
        status, _, payload = self.request_json("/processes?bogus=1")
        self.assertEqual(status, 400)
        self.assertEqual(payload["error"]["type"], "invalid_query")

    def test_non_integer_limit_is_rejected(self) -> None:
        status, _, payload = self.request_json("/processes?limit=abc")
        self.assertEqual(status, 400)
        self.assertEqual(payload["error"]["type"], "invalid_query")

    def test_limit_above_max_is_rejected(self) -> None:
        status, _, payload = self.request_json("/processes?limit=101")
        self.assertEqual(status, 400)
        self.assertEqual(payload["error"]["type"], "invalid_query")

    def test_detail_limit_above_max_is_rejected(self) -> None:
        status, _, payload = self.request_json(
            "/process?reference=CO1.NTC.11310885&limit=201"
        )
        self.assertEqual(status, 400)
        self.assertEqual(payload["error"]["type"], "invalid_query")

    def test_offset_above_max_is_rejected(self) -> None:
        status, _, payload = self.request_json("/processes?offset=1000001")
        self.assertEqual(status, 400)
        self.assertEqual(payload["error"]["type"], "invalid_query")

    def test_negative_offset_is_rejected(self) -> None:
        status, _, payload = self.request_json("/processes?offset=-1")
        self.assertEqual(status, 400)
        self.assertEqual(payload["error"]["type"], "invalid_query")

    def test_url_parameter_is_not_a_proxy(self) -> None:
        status, _, payload = self.request_json(
            "/processes?url=http%3A%2F%2Fexample.invalid%2F"
        )
        self.assertEqual(status, 400)
        self.assertEqual(payload["error"]["type"], "invalid_query")

    def test_process_requires_reference(self) -> None:
        status, _, payload = self.request_json("/process")
        self.assertEqual(status, 400)
        self.assertEqual(payload["error"]["type"], "invalid_request")

    def test_process_forwards(self) -> None:
        status, _, payload = self.request_json(
            "/process?reference=CO1.NTC.11310885&nit=900&limit=2"
        )
        self.assertEqual(status, 200)
        self.assertEqual(
            payload["params"],
            {"reference": "CO1.NTC.11310885", "nit": "900", "limit": 2},
        )

    def test_contracts_forwards(self) -> None:
        status, _, payload = self.request_json(
            "/contracts?process_id=P-1&contract_id=C-1&entity=SENA"
            "&nit=899&limit=4&offset=1"
        )
        self.assertEqual(status, 200)
        self.assertEqual(payload["tool"], "search_contracts")
        self.assertEqual(payload["params"]["contract_id"], "C-1")
        self.assertEqual(payload["params"]["limit"], 4)

    def test_processes_forward_extended_filters_as_strings(self) -> None:
        status, _, payload = self.request_json(
            "/processes?municipality=Santiago%20de%20Cali&unspsc=85100000"
            "&modality=Licitaci%C3%B3n&status=En%20ejecuci%C3%B3n"
            "&min_value=1.000.000&max_value=9.999.999&view=compact"
        )
        self.assertEqual(status, 200)
        params = payload["params"]
        self.assertEqual(params["municipality"], "Santiago de Cali")
        self.assertEqual(params["unspsc"], "85100000")
        self.assertEqual(params["modality"], "Licitación")
        self.assertEqual(params["status"], "En ejecución")
        self.assertEqual(params["min_value"], "1.000.000")
        self.assertEqual(params["max_value"], "9.999.999")
        self.assertEqual(params["view"], "compact")
        for name in ("municipality", "unspsc", "modality", "status", "min_value", "max_value", "view"):
            self.assertIsInstance(params[name], str)

    def test_processes_forward_text_and_unspsc_scopes(self) -> None:
        status, _, payload = self.request_json(
            "/processes?text=aseo&text_scope=title&unspsc=48131501"
            "&unspsc_scope=any"
        )
        self.assertEqual(status, 200)
        params = payload["params"]
        self.assertEqual(params["text"], "aseo")
        self.assertEqual(params["text_scope"], "title")
        self.assertEqual(params["unspsc"], "48131501")
        self.assertEqual(params["unspsc_scope"], "any")

    def test_invalid_view_is_rejected(self) -> None:
        for path in ("/processes?view=summary", "/contracts?view=summary"):
            with self.subTest(path=path):
                status, _, payload = self.request_json(path)
                self.assertEqual(status, 400)
                self.assertEqual(payload["error"]["type"], "invalid_query")

    def test_contracts_forward_extended_filters(self) -> None:
        status, _, payload = self.request_json(
            "/contracts?department=Antioquia&municipality=Medell%C3%ADn"
            "&unspsc=80111600&modality=Contrataci%C3%B3n%20directa"
            "&status=Celebrado&min_value=500.000&max_value=5.000.000"
            "&view=compact&limit=3"
        )
        self.assertEqual(status, 200)
        params = payload["params"]
        self.assertEqual(params["department"], "Antioquia")
        self.assertEqual(params["municipality"], "Medellín")
        self.assertEqual(params["unspsc"], "80111600")
        self.assertEqual(params["min_value"], "500.000")
        self.assertEqual(params["max_value"], "5.000.000")
        self.assertEqual(params["view"], "compact")
        self.assertEqual(params["limit"], 3)

    def test_paa_defaults(self) -> None:
        status, _, payload = self.request_json("/paa")
        self.assertEqual(status, 200)
        self.assertEqual(payload["tool"], "search_paa")
        params = payload["params"]
        self.assertIsNone(params["year"])
        self.assertEqual(params["limit"], 20)
        self.assertEqual(params["offset"], 0)
        self.assertEqual(params["text"], "")

    def test_paa_forwards_filters(self) -> None:
        status, _, payload = self.request_json(
            "/paa?text=salud&entity=Alcald%C3%ADa&nit=890399011"
            "&year=2026&unspsc=85100000&limit=5&offset=2"
        )
        self.assertEqual(status, 200)
        params = payload["params"]
        self.assertEqual(params["text"], "salud")
        self.assertEqual(params["entity"], "Alcaldía")
        self.assertEqual(params["year"], 2026)
        self.assertIsInstance(params["year"], int)
        self.assertEqual(params["limit"], 5)
        self.assertEqual(params["offset"], 2)

    def test_paa_year_bounds_are_accepted(self) -> None:
        for year in (PAA_YEAR_MIN, PAA_YEAR_MAX):
            with self.subTest(year=year):
                status, _, payload = self.request_json(f"/paa?year={year}")
                self.assertEqual(status, 200)
                self.assertEqual(payload["params"]["year"], year)

    def test_paa_malformed_year_is_rejected(self) -> None:
        for query in (
            "year=abc",
            "year=1900",
            "year=1999",
            "year=2101",
            "year=-1",
        ):
            with self.subTest(query=query):
                status, _, payload = self.request_json(f"/paa?{query}")
                self.assertEqual(status, 400)
                self.assertEqual(payload["error"]["type"], "invalid_query")

    def test_paa_limit_above_max_is_rejected(self) -> None:
        status, _, payload = self.request_json("/paa?limit=101")
        self.assertEqual(status, 400)
        self.assertEqual(payload["error"]["type"], "invalid_query")

    def test_paa_unknown_parameter_is_rejected(self) -> None:
        status, _, payload = self.request_json("/paa?url=http%3A%2F%2Fexample.invalid")
        self.assertEqual(status, 400)
        self.assertEqual(payload["error"]["type"], "invalid_query")

    def test_contract_history_forwards(self) -> None:
        status, _, payload = self.request_json(
            "/contract-history?contract_id=CO1.PCCNTR.8720065&limit=5"
        )
        self.assertEqual(status, 200)
        self.assertEqual(payload["tool"], "get_contract_history")
        self.assertEqual(
            payload["params"],
            {"contract_id": "CO1.PCCNTR.8720065", "limit": 5},
        )

    def test_contract_history_default_limit(self) -> None:
        status, _, payload = self.request_json(
            "/contract-history?contract_id=CO1.PCCNTR.8720065"
        )
        self.assertEqual(status, 200)
        self.assertEqual(payload["params"]["limit"], 10)

    def test_contract_history_requires_contract_id(self) -> None:
        status, _, payload = self.request_json("/contract-history")
        self.assertEqual(status, 400)
        self.assertEqual(payload["error"]["type"], "invalid_request")

    def test_contract_history_limit_cap_is_enforced(self) -> None:
        status, _, payload = self.request_json(
            "/contract-history?contract_id=CO1.PCCNTR.8720065&limit=31"
        )
        self.assertEqual(status, 400)
        self.assertEqual(payload["error"]["type"], "invalid_query")

    def test_contract_history_unknown_parameter_is_rejected(self) -> None:
        status, _, payload = self.request_json(
            "/contract-history?contract_id=CO1.PCCNTR.8720065&url=x"
        )
        self.assertEqual(status, 400)
        self.assertEqual(payload["error"]["type"], "invalid_query")

    def test_contract_history_partial_failure_is_502_with_body(self) -> None:
        self.fake_research.get_contract_history = mock.Mock(
            return_value=PARTIAL_HISTORY_PAYLOAD
        )
        status, headers, payload = self.request_json(
            "/contract-history?contract_id=CO1.PCCNTR.8720065&limit=5"
        )
        self.assertEqual(status, 502)
        self.assertEqual(payload, PARTIAL_HISTORY_PAYLOAD)
        self.assertIn("application/json", headers.get("content-type", ""))

    def test_research_unavailable_is_upstream_error(self) -> None:
        with mock.patch.object(cli_mod, "_research", None):
            with mock.patch.object(
                cli_mod.importlib,
                "import_module",
                side_effect=ImportError("no research"),
            ):
                status, _, payload = self.request_json("/paa?text=salud")
        self.assertEqual(status, 502)
        self.assertEqual(payload["error"]["type"], "upstream_error")
        self.assertIn("research", payload["error"]["message"])

    def test_untrusted_host_is_rejected_before_core(self) -> None:
        status, _, payload = self.request_json(
            "/sources", host=f"evil.example:{self.port}"
        )
        self.assertEqual(status, 403)
        self.assertEqual(payload["error"]["type"], "forbidden_host")
        self.assertEqual(self.fake.calls, [])

    def test_host_with_wrong_port_is_rejected(self) -> None:
        status, _, payload = self.request_json(
            "/health", host=f"127.0.0.1:{self.port + 1}"
        )
        self.assertEqual(status, 403)
        self.assertEqual(payload["error"]["type"], "forbidden_host")

    def test_host_without_port_is_rejected(self) -> None:
        status, _, payload = self.request_json("/health", host="127.0.0.1")
        self.assertEqual(status, 403)
        self.assertEqual(payload["error"]["type"], "invalid_host")

    def test_localhost_host_is_accepted(self) -> None:
        status, _, payload = self.request_json(
            "/health", host=f"localhost:{self.port}"
        )
        self.assertEqual(status, 200)
        self.assertEqual(payload["status"], "ok")

    def test_missing_host_on_http_1_1_is_rejected(self) -> None:
        status, _, payload = self.request_json("/health", send_host=False)
        self.assertEqual(status, 400)
        self.assertEqual(payload["error"]["type"], "host_required")

    def test_untrusted_origin_is_rejected_before_core(self) -> None:
        status, _, payload = self.request_json(
            "/sources", origin="http://evil.example"
        )
        self.assertEqual(status, 403)
        self.assertEqual(payload["error"]["type"], "forbidden_origin")
        self.assertEqual(self.fake.calls, [])

    def test_null_origin_is_rejected(self) -> None:
        status, _, payload = self.request_json("/health", origin="null")
        self.assertEqual(status, 403)
        self.assertEqual(payload["error"]["type"], "forbidden_origin")

    def test_trusted_local_origin_is_accepted(self) -> None:
        status, _, payload = self.request_json(
            "/health", origin=f"http://127.0.0.1:{self.port}"
        )
        self.assertEqual(status, 200)
        self.assertEqual(payload["status"], "ok")

    def test_http_1_0_with_host_is_accepted(self) -> None:
        request = (
            f"GET /health HTTP/1.0\r\n"
            f"Host: 127.0.0.1:{self.port}\r\n"
            f"\r\n"
        ).encode("ascii")
        status, payload = self.raw_request(request)
        self.assertEqual(status, 200)
        self.assertEqual(payload["status"], "ok")

    def test_openapi_is_self_describing(self) -> None:
        status, headers, payload = self.request_json("/openapi.json")
        self.assertEqual(status, 200)
        self.assertTrue(payload["openapi"].startswith("3."))
        for path in (
            "/health",
            "/sources",
            "/processes",
            "/process",
            "/contracts",
            "/paa",
            "/contract-history",
            "/openapi.json",
        ):
            self.assertIn(path, payload["paths"])
        self.assertIn("Error", payload["components"]["schemas"])
        self.assertIn(str(self.port), payload["servers"][0]["url"])
        self.assertNotIn("access-control-allow-origin", headers)

    def test_openapi_describes_new_filters_and_research_paths(self) -> None:
        _, _, payload = self.request_json("/openapi.json")
        self.assertEqual(payload["info"]["version"], "0.2.0")

        def param_names(path: str) -> set[str]:
            params = payload["paths"][path]["get"]["parameters"]
            return {param["name"] for param in params}

        expected_new = {
            "municipality",
            "unspsc",
            "modality",
            "status",
            "min_value",
            "max_value",
            "view",
        }
        self.assertTrue(
            expected_new | {"text_scope", "unspsc_scope"}
            <= param_names("/processes")
        )
        self.assertTrue(expected_new | {"department"} <= param_names("/contracts"))
        self.assertEqual(
            param_names("/paa"),
            {"text", "entity", "nit", "year", "unspsc", "limit", "offset"},
        )
        self.assertEqual(
            param_names("/contract-history"), {"contract_id", "limit"}
        )

        history_params = {
            param["name"]: param
            for param in payload["paths"]["/contract-history"]["get"]["parameters"]
        }
        self.assertTrue(history_params["contract_id"]["required"])
        self.assertEqual(history_params["limit"]["schema"]["maximum"], 30)
        self.assertEqual(history_params["limit"]["schema"]["default"], 10)

        paa_params = {
            param["name"]: param
            for param in payload["paths"]["/paa"]["get"]["parameters"]
        }
        self.assertEqual(paa_params["limit"]["schema"]["maximum"], 100)
        self.assertEqual(paa_params["offset"]["schema"]["maximum"], 1000000)
        self.assertEqual(paa_params["year"]["schema"]["minimum"], PAA_YEAR_MIN)
        self.assertEqual(paa_params["year"]["schema"]["maximum"], PAA_YEAR_MAX)

        process_params = {
            param["name"]: param
            for param in payload["paths"]["/processes"]["get"]["parameters"]
        }
        self.assertEqual(process_params["min_value"]["schema"]["type"], "string")
        self.assertEqual(process_params["max_value"]["schema"]["type"], "string")
        self.assertEqual(process_params["view"]["schema"]["default"], "full")
        self.assertEqual(
            process_params["view"]["schema"]["enum"], ["compact", "full"]
        )
        self.assertEqual(
            process_params["text_scope"]["schema"]["default"], "any"
        )
        self.assertEqual(
            process_params["text_scope"]["schema"]["enum"], ["any", "title"]
        )
        self.assertEqual(
            process_params["unspsc_scope"]["schema"]["default"], "principal"
        )
        self.assertEqual(
            process_params["unspsc_scope"]["schema"]["enum"],
            ["principal", "any"],
        )

    def test_method_not_allowed(self) -> None:
        status, headers, payload = self.request_json("/processes", method="POST")
        self.assertEqual(status, 405)
        self.assertEqual(headers["allow"], "GET")
        self.assertEqual(payload["error"]["type"], "method_not_allowed")

    def test_unknown_path(self) -> None:
        status, _, payload = self.request_json("/does-not-exist")
        self.assertEqual(status, 404)
        self.assertEqual(payload["error"]["type"], "not_found")

    def test_no_cors_headers_anywhere(self) -> None:
        for path in ("/health", "/processes?bogus=1", "/missing"):
            _, headers, _ = self.request(path)
            self.assertNotIn("access-control-allow-origin", headers)
            self.assertNotIn("access-control-allow-credentials", headers)

    def test_absolute_request_target_is_rejected(self) -> None:
        status, _, payload = self.request_json(
            "http://example.invalid/health",
            host=f"127.0.0.1:{self.port}",
        )
        self.assertEqual(status, 400)
        self.assertEqual(payload["error"]["type"], "invalid_request")


class ApiBindingTests(unittest.TestCase):
    def test_non_loopback_bind_is_refused_before_listening(self) -> None:
        for host in ("0.0.0.0", "192.168.1.10", "::1", "example.com"):
            with self.subTest(host=host):
                with self.assertRaises(ValueError):
                    api_mod.create_server(host, 0)

    def test_api_main_refuses_public_host(self) -> None:
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            code = api_mod.main(["--host", "0.0.0.0", "--port", "9"])
        self.assertEqual(code, 2)
        self.assertIn("loopback", stderr.getvalue())

    def test_localhost_normalizes_to_loopback(self) -> None:
        server = api_mod.create_server("localhost", 0)
        try:
            self.assertEqual(server.server_address[0], "127.0.0.1")
        finally:
            server.server_close()


def _sdk_available() -> bool:
    try:
        from mcp.server.fastmcp import FastMCP  # noqa: F401
    except Exception:
        return False
    return True


def _call_tool(server, name: str, arguments: dict):
    result = asyncio.run(server.call_tool(name, arguments))
    if isinstance(result, tuple):
        blocks = result[0]
    elif isinstance(result, list):
        blocks = result
    else:
        blocks = [result]

    if isinstance(result, dict):
        return result

    payloads = []
    for block in blocks:
        text = getattr(block, "text", None)
        if text is None:
            continue
        try:
            payloads.append(json.loads(text))
        except json.JSONDecodeError:
            continue
    if len(payloads) == 1:
        return payloads[0]
    return payloads


@unittest.skipUnless(_sdk_available(), "optional mcp SDK is not installed")
class McpIntegrationTests(FakeCoreMixin):
    def test_six_tools_are_registered(self) -> None:
        server = mcp_mod.build_server()
        tools = asyncio.run(server.list_tools())
        names = {tool.name for tool in tools}
        self.assertEqual(
            names,
            {
                "search_processes",
                "get_process",
                "search_contracts",
                "search_paa",
                "get_contract_history",
                "sources",
            },
        )

    def test_tools_declare_read_only_annotations(self) -> None:
        server = mcp_mod.build_server()
        tools = asyncio.run(server.list_tools())
        self.assertEqual(len(tools), 6)
        for tool in tools:
            with self.subTest(tool=tool.name):
                annotations = tool.annotations
                self.assertIsNotNone(annotations)
                self.assertTrue(annotations.readOnlyHint)
                self.assertFalse(annotations.destructiveHint)
                self.assertTrue(annotations.idempotentHint)
                self.assertTrue(annotations.openWorldHint)

    def test_search_tools_expose_new_filter_schema(self) -> None:
        server = mcp_mod.build_server()
        tools = {tool.name: tool for tool in asyncio.run(server.list_tools())}
        process_fields = set(tools["search_processes"].inputSchema["properties"])
        contract_fields = set(tools["search_contracts"].inputSchema["properties"])
        expected = {
            "municipality",
            "unspsc",
            "modality",
            "status",
            "min_value",
            "max_value",
            "view",
        }
        self.assertTrue(
            expected | {"text_scope", "unspsc_scope"} <= process_fields
        )
        self.assertTrue(expected | {"department"} <= contract_fields)
        self.assertNotIn("text_scope", contract_fields)
        self.assertNotIn("unspsc_scope", contract_fields)
        self.assertEqual(
            set(tools["search_paa"].inputSchema["properties"]),
            {"text", "entity", "nit", "year", "unspsc", "limit", "offset"},
        )
        self.assertEqual(
            set(tools["get_contract_history"].inputSchema["properties"]),
            {"contract_id", "limit"},
        )

    def test_search_processes_tool_calls_core(self) -> None:
        server = mcp_mod.build_server()
        payload = _call_tool(
            server, "search_processes", {"text": "hospital", "limit": 3}
        )
        self.assertEqual(payload["tool"], "search_processes")
        self.assertEqual(payload["params"]["text"], "hospital")
        self.assertEqual(payload["params"]["limit"], 3)
        self.assertEqual(payload["params"]["view"], "full")

    def test_search_processes_tool_forwards_extended_filters(self) -> None:
        server = mcp_mod.build_server()
        payload = _call_tool(
            server,
            "search_processes",
            {
                "municipality": "Cali",
                "unspsc": "85100000",
                "modality": "Licitación",
                "status": "En ejecución",
                "min_value": "1.000.000",
                "max_value": "9.999.999",
                "view": "compact",
                "text_scope": "title",
                "unspsc_scope": "any",
            },
        )
        params = payload["params"]
        self.assertEqual(params["municipality"], "Cali")
        self.assertEqual(params["min_value"], "1.000.000")
        self.assertEqual(params["max_value"], "9.999.999")
        self.assertEqual(params["view"], "compact")
        self.assertEqual(params["text_scope"], "title")
        self.assertEqual(params["unspsc_scope"], "any")

    def test_search_contracts_tool_forwards_department_and_filters(self) -> None:
        server = mcp_mod.build_server()
        payload = _call_tool(
            server,
            "search_contracts",
            {"department": "Antioquia", "status": "Celebrado"},
        )
        params = payload["params"]
        self.assertEqual(params["department"], "Antioquia")
        self.assertEqual(params["status"], "Celebrado")
        self.assertEqual(params["view"], "full")

    def test_search_paa_tool_calls_research(self) -> None:
        server = mcp_mod.build_server()
        payload = _call_tool(
            server,
            "search_paa",
            {"text": "salud", "year": 2026, "limit": 4},
        )
        self.assertEqual(payload["tool"], "search_paa")
        self.assertEqual(payload["params"]["text"], "salud")
        self.assertEqual(payload["params"]["year"], 2026)
        self.assertEqual(payload["params"]["limit"], 4)

    def test_contract_history_tool_calls_research(self) -> None:
        server = mcp_mod.build_server()
        payload = _call_tool(
            server,
            "get_contract_history",
            {"contract_id": "CO1.PCCNTR.8720065", "limit": 5},
        )
        self.assertEqual(payload["tool"], "get_contract_history")
        self.assertEqual(payload["params"]["contract_id"], "CO1.PCCNTR.8720065")
        self.assertEqual(payload["params"]["limit"], 5)

    def test_contract_history_tool_preserves_partial_failure_payload(self) -> None:
        server = mcp_mod.build_server()
        self.fake_research.get_contract_history = mock.Mock(
            return_value=PARTIAL_HISTORY_PAYLOAD
        )
        payload = _call_tool(
            server,
            "get_contract_history",
            {"contract_id": "CO1.PCCNTR.8720065", "limit": 5},
        )
        self.assertEqual(payload, PARTIAL_HISTORY_PAYLOAD)

    def test_sources_tool_calls_core(self) -> None:
        server = mcp_mod.build_server()
        payload = _call_tool(server, "sources", {})
        self.assertEqual(payload["tool"], "sources")


@unittest.skipIf(_sdk_available(), "mcp SDK is installed")
class McpWithoutSdkTests(unittest.TestCase):
    def test_main_reports_missing_sdk_on_stderr_only(self) -> None:
        stdout = io.StringIO()
        stderr = io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = mcp_mod.main([])
        self.assertEqual(code, 2)
        self.assertEqual(stdout.getvalue(), "")
        self.assertIn("mcp", stderr.getvalue().lower())


class McpImportTests(unittest.TestCase):
    def test_import_does_not_write_to_stdout(self) -> None:
        env = dict(os.environ)
        env["PYTHONPATH"] = str(ROOT) + (
            os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else ""
        )
        completed = subprocess.run(
            [sys.executable, "-c", "import secop_colombia.mcp_server"],
            cwd=str(ROOT),
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(completed.stdout, "")


if __name__ == "__main__":
    unittest.main()
