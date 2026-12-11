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
        entity: str = "",
        nit: str = "",
        department: str = "",
        since: str = "",
        until: str = "",
        limit: int = 20,
        offset: int = 0,
    ) -> dict:
        return self._record(
            "search_processes",
            {
                "text": text,
                "entity": entity,
                "nit": nit,
                "department": department,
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
                "limit": limit,
                "offset": offset,
            },
        )

    def sources(self) -> dict:
        return self._record("sources", {})


class FakeCoreMixin(unittest.TestCase):
    def setUp(self) -> None:
        super().setUp()
        self.fake = FakeCore()
        patcher = mock.patch.object(cli_mod, "_core", self.fake)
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
                "entity": "Alcaldía de Cali",
                "nit": "900123456",
                "department": "Valle del Cauca",
                "since": "2024-01-01",
                "until": "2024-12-31",
                "limit": 7,
                "offset": 3,
            },
        )

    def test_search_defaults(self) -> None:
        code, out = self.run_cli("search")
        self.assertEqual(code, 0)
        params = json.loads(out)["params"]
        self.assertEqual(params["limit"], 20)
        self.assertEqual(params["offset"], 0)
        self.assertEqual(params["text"], "")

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
            "/openapi.json",
        ):
            self.assertIn(path, payload["paths"])
        self.assertIn("Error", payload["components"]["schemas"])
        self.assertIn(str(self.port), payload["servers"][0]["url"])
        self.assertNotIn("access-control-allow-origin", headers)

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
    def test_four_tools_are_registered(self) -> None:
        server = mcp_mod.build_server()
        tools = asyncio.run(server.list_tools())
        names = {tool.name for tool in tools}
        self.assertEqual(
            names,
            {"search_processes", "get_process", "search_contracts", "sources"},
        )

    def test_tools_declare_read_only_annotations(self) -> None:
        server = mcp_mod.build_server()
        tools = asyncio.run(server.list_tools())
        self.assertEqual(len(tools), 4)
        for tool in tools:
            with self.subTest(tool=tool.name):
                annotations = tool.annotations
                self.assertIsNotNone(annotations)
                self.assertTrue(annotations.readOnlyHint)
                self.assertFalse(annotations.destructiveHint)
                self.assertTrue(annotations.idempotentHint)
                self.assertTrue(annotations.openWorldHint)

    def test_search_processes_tool_calls_core(self) -> None:
        server = mcp_mod.build_server()
        payload = _call_tool(
            server, "search_processes", {"text": "hospital", "limit": 3}
        )
        self.assertEqual(payload["tool"], "search_processes")
        self.assertEqual(payload["params"]["text"], "hospital")
        self.assertEqual(payload["params"]["limit"], 3)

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
