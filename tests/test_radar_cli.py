"""Verificación de la CLI del barrido sin acceder a Socrata."""

import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from secop_colombia import cli


class RadarCliTests(unittest.TestCase):
    def invoke(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            status = cli.main(list(args))
        return status, json.loads(out.getvalue())

    @mock.patch("secop_colombia.radar.run_radar")
    def test_summary_is_preserved_for_partial_run(self, run):
        run.return_value = {"ok": False, "kind": "radar", "lanes": []}
        status, payload = self.invoke(
            "radar", "config.json", "--state", "result.json", "--max-pages", "3"
        )
        self.assertEqual(status, 1)
        self.assertEqual(payload, run.return_value)
        run.assert_called_once_with("config.json", "result.json", max_pages=3)

    @mock.patch("secop_colombia.radar.run_radar")
    def test_complete_run_returns_zero(self, run):
        run.return_value = {"ok": True, "kind": "radar"}
        status, payload = self.invoke("radar", "config.json", "--state", "result.json")
        self.assertEqual(status, 0)
        self.assertEqual(payload, run.return_value)

    @mock.patch("secop_colombia.radar.run_radar")
    def test_bad_config_returns_invalid_error(self, run):
        run.side_effect = ValueError("bad config")
        status, payload = self.invoke("radar", "config.json", "--state", "result.json")
        self.assertEqual(status, 2)
        self.assertEqual(payload["error"], {"type": "invalid", "message": "bad config"})

    def test_shipped_profile_wires_real_cli_and_search_functions(self):
        profile = Path(__file__).resolve().parents[1] / "templates" / "radar-exequial.json"

        def small_page(dataset_id, params, *, required_identifier):
            identifier = "CO1.REQ.123" if required_identifier == "id_del_proceso" else "PAA-123"
            row = {required_identifier: identifier, "documento_proveedor": "NO-GUARDAR"}
            if required_identifier == "id_del_proceso":
                row.update(
                    nombre_del_procedimiento="Servicios exequiales",
                    codigo_principal_de_categoria="V1.85171500",
                )
            return [row], 200, f"https://www.datos.gov.co/resource/{dataset_id}.json"

        with tempfile.TemporaryDirectory() as folder, mock.patch(
            "secop_colombia.core._http_get", side_effect=small_page
        ) as get:
            state = Path(folder) / "test.secop-state.json"
            status, payload = self.invoke(
                "radar", str(profile), "--state", str(state), "--max-pages", "1"
            )
            self.assertEqual(status, 0, payload)
            self.assertTrue(payload["ok"])
            self.assertTrue(state.is_file())
            saved = state.read_text(encoding="utf-8")
            self.assertIn("CO1.REQ.123", saved)
            self.assertIn("PAA-123", saved)
            self.assertNotIn("NO-GUARDAR", saved)
            self.assertNotIn("CO1.REQ.123", json.dumps(payload))
            self.assertEqual(get.call_count, 3)
            status, payload = self.invoke("radar", str(profile), "--state", str(state))
            self.assertEqual(status, 0, payload)
            self.assertEqual(get.call_count, 3)
