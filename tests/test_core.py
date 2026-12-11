"""Offline stdlib unittest coverage for ``secop_colombia.core``.

Run from the repository root:

    python -m unittest discover -s tests -v

No network access is used. The upstream HTTP layer is replaced with fakes.
"""

from __future__ import annotations

import io
import http.client
import json
import ssl
import sys
import types
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from secop_colombia import core  # noqa: E402


PROCESS_URL = "https://www.datos.gov.co/resource/p6dx-8zbt.json"
CONTRACT_URL = "https://www.datos.gov.co/resource/jbjy-vk9h.json"


def _process_row(**overrides):
    row = {
        "id_del_proceso": "CO1.REQ.11412469",
        "id_del_portafolio": "CO1.BDOS.11215609",
        "referencia_del_proceso": "SDS-SASI-007-2026",
        "nombre_del_procedimiento": "Servicios de aseo",
        "entidad": "MUNICIPIO DE BUCARAMANGA",
        "nit_entidad": "890201222",
        "departamento_entidad": "Santander",
        "fase": "Presentación de observaciones",
        "estado_del_procedimiento": "Publicado",
        "fecha_de_publicacion_del": "2026-01-02T00:00:00.000",
        "urlproceso": {
            "url": (
                "https://community.secop.gov.co/Public/Tendering/"
                "OpportunityDetail/Index?noticeUID=CO1.NTC.11310885"
            )
        },
    }
    row.update(overrides)
    return row


def _contract_row(**overrides):
    row = {
        "nombre_entidad": "GOBERNACION DEL VALLE",
        "nit_entidad": "890399029",
        "departamento": "Valle del Cauca",
        "proceso_de_compra": "CO1.BDOS.1554307",
        "id_contrato": "CO1.PCCNTR.1984757",
        "referencia_del_contrato": "1.260-59.2-0113",
        "estado_contrato": "Aprobado",
        "fecha_de_firma": "2020-11-11T18:44:10.406",
        "valor_del_contrato": "7600000",
        "urlproceso": {"url": "https://community.secop.gov.co/example"},
    }
    row.update(overrides)
    return row


class _FakeResponse:
    def __init__(self, body=b"[]", url=PROCESS_URL, status=200):
        self._body = body
        self._url = url
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def read(self, size=-1):
        if size is None or size < 0:
            return self._body
        return self._body[:size]

    def geturl(self):
        return self._url


class _FakeOpener:
    def __init__(self, response=None, exc=None):
        self.response = response
        self.exc = exc
        self.last_request = None
        self.last_timeout = None
        self.calls = 0

    def open(self, request, timeout=None):
        self.calls += 1
        self.last_request = request
        self.last_timeout = timeout
        if self.exc is not None:
            raise self.exc
        return self.response


class _ScriptedOpener:
    """Replay outcomes in order and record every attempt made by the core."""

    def __init__(self, outcomes):
        self._outcomes = list(outcomes)
        self.requests = []
        self.timeouts = []

    @property
    def calls(self):
        return len(self.requests)

    def open(self, request, timeout=None):
        self.requests.append(request)
        self.timeouts.append(timeout)
        outcome = self._outcomes.pop(0)
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome


def _http_error(code, body=b"", url=PROCESS_URL):
    return urllib.error.HTTPError(
        url, code, "upstream error", {}, io.BytesIO(body)
    )


class SourcesTests(unittest.TestCase):
    def test_catalog_has_verified_datasets_and_flags(self):
        result = core.sources()
        self.assertTrue(result["ok"])
        self.assertEqual(result["kind"], "sources")
        by_key = {item["key"]: item for item in result["items"]}
        self.assertTrue(by_key["processes"]["query_lane"])
        self.assertTrue(by_key["contracts"]["query_lane"])
        self.assertFalse(by_key["secop_i_processes"]["query_lane"])
        self.assertIn("secop_ii", result["official_links"])
        self.assertEqual(result["result_url_hosts"], ["community.secop.gov.co"])
        self.assertGreaterEqual(result["count"], 3)
        self.assertEqual(result["count"], len(result["items"]))
        self.assertEqual(result["envelope"]["count"], result["count"])
        for dataset_id in ("p6dx-8zbt", "jbjy-vk9h", "f789-7hwg"):
            self.assertIn(dataset_id, result["dataset_ids"])
        self.assertEqual(len(result["dataset_ids"]), len(set(result["dataset_ids"])))
        self.assertEqual(
            len({item["dataset_id"] for item in result["items"]}),
            len(result["items"]),
        )
        by_dataset = {item["dataset_id"]: item for item in result["items"]}
        self.assertEqual(by_dataset["p6dx-8zbt"]["key"], "processes")
        self.assertEqual(by_dataset["jbjy-vk9h"]["key"], "contracts")
        self.assertTrue(any("query_lane=True" in note for note in result["notes"]))
        self.assertTrue(any("no network" in note for note in result["notes"]))
        self.assertTrue(any("never" in note for note in result["notes"]))

    def test_research_sources_are_appended_with_their_metadata(self):
        research = types.ModuleType("secop_colombia.research")
        research.research_sources = lambda: [
            {
                "key": "paa",
                "dataset_id": "9sue-ezhx",
                "name": "SECOP II - Plan Anual de Adquisiciones",
                "query_lane": True,
                "role": "planning",
            }
        ]
        with mock.patch.dict(sys.modules, {"secop_colombia.research": research}):
            result = core.sources()
        entries = {item["key"]: item for item in result["items"]}
        self.assertIn("paa", entries)
        self.assertEqual(entries["paa"]["dataset_id"], "9sue-ezhx")
        self.assertEqual(entries["paa"]["role"], "planning")
        self.assertIn("9sue-ezhx", result["dataset_ids"])
        self.assertEqual(result["count"], 4)
        self.assertEqual(result["envelope"]["count"], 4)

    def test_research_duplicate_dataset_ids_keep_first_core_entry(self):
        research = types.ModuleType("secop_colombia.research")
        research.research_sources = lambda: [
            {
                "key": "contract_history",
                "dataset_id": "jbjy-vk9h",
                "name": "SECOP II - Contratos Electrónicos (history role)",
                "query_lane": True,
                "role": "history",
            },
            {
                "key": "paa",
                "dataset_id": "9sue-ezhx",
                "name": "SECOP II - Plan Anual de Adquisiciones",
                "query_lane": True,
                "role": "planning",
            },
        ]
        with mock.patch.dict(sys.modules, {"secop_colombia.research": research}):
            result = core.sources()
        self.assertEqual(
            result["dataset_ids"],
            ["p6dx-8zbt", "jbjy-vk9h", "f789-7hwg", "9sue-ezhx"],
        )
        self.assertEqual(result["count"], 4)
        contracts_items = [
            item for item in result["items"] if item["dataset_id"] == "jbjy-vk9h"
        ]
        self.assertEqual(len(contracts_items), 1)
        self.assertEqual(contracts_items[0]["key"], "contracts")
        self.assertEqual(
            contracts_items[0]["name"], "SECOP II - Contratos Electrónicos"
        )
        self.assertNotIn(
            "contract_history", {item["key"] for item in result["items"]}
        )


class SearchProcessesTests(unittest.TestCase):
    def test_builds_safe_filters_and_echoes_query(self):
        rows = [_process_row() for _ in range(2)]
        with mock.patch.object(
            core, "_http_get", return_value=(rows, 200, PROCESS_URL)
        ) as http_get:
            result = core.search_processes(
                text="aseo",
                entity="O'Higgins",
                nit="890201222-1",
                department="Santander",
                since="2026-01-01",
                until="2026-01-31",
                limit=10,
                offset=5,
            )

        _dataset_id, params = http_get.call_args.args
        params_map = dict(params)
        self.assertEqual(params_map["$q"], "aseo")
        self.assertEqual(params_map["$limit"], "11")
        self.assertEqual(params_map["$offset"], "5")
        where = params_map["$where"]
        self.assertIn("nit_entidad = '890201222'", where)
        self.assertIn("departamento_entidad = 'Santander'", where)
        self.assertIn("contains(lower(entidad), 'o''higgins')", where)
        self.assertIn("fecha_de_publicacion_del >= '2026-01-01T00:00:00'", where)
        self.assertIn("fecha_de_publicacion_del <= '2026-01-31T23:59:59.999'", where)
        self.assertNotIn("890201222-1", where)
        self.assertEqual(result["kind"], "process_search")
        self.assertEqual(result["dataset_id"], "p6dx-8zbt")
        self.assertEqual(result["count"], 2)
        self.assertEqual(result["query"]["nit"], "890201222")
        self.assertEqual(result["envelope"]["limit"], 10)
        self.assertEqual(result["envelope"]["offset"], 5)
        self.assertEqual(result["envelope"]["returned"], 2)
        self.assertFalse(result["envelope"]["has_more"])
        self.assertIsNone(result["envelope"]["next_offset"])
        self.assertIn("urlproceso", result["items"][0])
        self.assertIsInstance(result["items"][0]["urlproceso"], str)
        self.assertEqual(
            result["items"][0]["id_del_portafolio"], "CO1.BDOS.11215609"
        )
        self.assertTrue(any("check-digit" in note for note in result["notes"]))

    def test_structured_filters_and_compact_projection(self):
        row = _process_row(
            ciudad_entidad="Bucaramanga",
            codigo_principal_de_categoria="V1.85171500",
            modalidad_de_contratacion="Licitación pública",
            estado_del_procedimiento="Publicado",
            precio_base="235000000",
            valor_total_adjudicacion="230000000",
            adjudicado="Si",
            fecha_de_ultima_publicaci="2026-01-03T00:00:00.000",
            fecha_de_recepcion_de="2026-01-10T00:00:00.000",
            fecha_de_apertura_efectiva="2026-01-11T00:00:00.000",
            fecha_adjudicacion="2026-02-01T00:00:00.000",
        )
        with mock.patch.object(
            core, "_http_get", return_value=([row], 200, PROCESS_URL)
        ) as http_get:
            result = core.search_processes(
                municipality="bucaramanga",
                unspsc="V1.85171500",
                modality="licitación pública",
                status="publicado",
                min_value="100000000",
                max_value="500000000",
                view="compact",
            )

        _dataset_id, params = http_get.call_args.args
        params_map = dict(params)
        where = params_map["$where"]
        self.assertIn("ciudad_entidad = 'bucaramanga'", where)
        self.assertIn("lower(ciudad_entidad) = lower('bucaramanga')", where)
        self.assertIn("codigo_principal_de_categoria = 'V1.85171500'", where)
        self.assertIn("modalidad_de_contratacion = 'licitación pública'", where)
        self.assertIn("estado_del_procedimiento = 'publicado'", where)
        self.assertIn("precio_base >= 100000000", where)
        self.assertIn("precio_base <= 500000000", where)

        selected = params_map["$select"].split(",")
        for field in (
            "id_del_proceso",
            "id_del_portafolio",
            "fase",
            "estado_del_procedimiento",
            "precio_base",
            "fecha_de_publicacion_del",
            "urlproceso",
        ):
            self.assertIn(field, selected)
        for forbidden in (
            "nit_del_proveedor_adjudicado",
            "nombre_del_proveedor",
            "codigoproveedor",
            "descripci_n_del_procedimiento",
        ):
            self.assertNotIn(forbidden, selected)

        self.assertEqual(result["query"]["unspsc"], "85171500")
        self.assertEqual(result["query"]["municipality"], "bucaramanga")
        self.assertEqual(result["query"]["view"], "compact")
        self.assertEqual(result["envelope"]["view"], "compact")
        item = result["items"][0]
        for field in (
            "id_del_proceso",
            "id_del_portafolio",
            "fase",
            "estado_del_procedimiento",
            "precio_base",
            "fecha_de_publicacion_del",
            "urlproceso",
        ):
            self.assertIn(field, item)

    def test_bare_unspsc_matches_only_stored_v1_variant(self):
        with mock.patch.object(
            core, "_http_get", return_value=([_process_row()], 200, PROCESS_URL)
        ) as http_get:
            result = core.search_processes(unspsc="85171500")
        _dataset_id, params = http_get.call_args.args
        self.assertEqual(
            dict(params)["$where"],
            "codigo_principal_de_categoria = 'V1.85171500'",
        )
        self.assertEqual(result["query"]["unspsc"], "85171500")
        self.assertTrue(any("principal category code" in n for n in result["notes"]))

    def test_default_text_scope_sends_the_query_unchanged(self):
        text = "salud 100% O'Higgins_x"
        with mock.patch.object(
            core, "_http_get", return_value=([_process_row()], 200, PROCESS_URL)
        ) as http_get:
            result = core.search_processes(text=text)
        _dataset_id, params = http_get.call_args.args
        params_map = dict(params)
        self.assertEqual(params_map["$q"], text)
        self.assertNotIn(
            "nombre_del_procedimiento", params_map.get("$where", "")
        )
        self.assertEqual(result["query"]["text_scope"], "any")
        self.assertEqual(result["envelope"]["filters"]["text_scope"], "any")
        self.assertTrue(any("full-text search" in n for n in result["notes"]))

    def test_title_text_scope_uses_sanitised_quoted_contains(self):
        row = _process_row(nombre_del_procedimiento="Servicios de aseo")
        with mock.patch.object(
            core, "_http_get", return_value=([row], 200, PROCESS_URL)
        ) as http_get:
            result = core.search_processes(
                text="ASEO 100%_O'Higgins",
                text_scope="title",
            )
        _dataset_id, params = http_get.call_args.args
        params_map = dict(params)
        self.assertNotIn("$q", params_map)
        self.assertIn(
            "contains(lower(nombre_del_procedimiento), 'aseo 100 o''higgins')",
            params_map["$where"],
        )
        self.assertEqual(result["query"]["text_scope"], "title")
        self.assertEqual(result["envelope"]["filters"]["text_scope"], "title")
        self.assertTrue(
            any("substring search on nombre_del_procedimiento" in n for n in result["notes"])
        )
        self.assertTrue(
            any("wildcard characters" in n for n in result["notes"])
        )

    def test_title_text_scope_requires_text_and_rejects_unknown_scope(self):
        with self.assertRaises(ValueError):
            core.search_processes(text_scope="title")
        with self.assertRaises(ValueError):
            core.search_processes(text="x", text_scope="description")
        with self.assertRaises(ValueError):
            core.search_processes(text="%_", text_scope="title")

    def test_unspsc_any_scope_matches_exact_additional_tokens(self):
        row = _process_row(
            codigo_principal_de_categoria="V1.85171500",
            categorias_adicionales="V148131501",
        )
        with mock.patch.object(
            core, "_http_get", return_value=([row], 200, PROCESS_URL)
        ) as http_get:
            result = core.search_processes(
                unspsc="48131501",
                unspsc_scope="any",
            )
        _dataset_id, params = http_get.call_args.args
        params_map = dict(params)
        where = params_map["$where"]
        self.assertIn("codigo_principal_de_categoria = 'V1.48131501'", where)
        self.assertIn("categorias_adicionales = 'V148131501'", where)
        self.assertIn(
            "starts_with(categorias_adicionales, 'V148131501,')", where
        )
        self.assertIn(
            "contains(categorias_adicionales, ', V148131501,')", where
        )
        self.assertIn("categorias_adicionales LIKE '%, V148131501'", where)
        # The dotted published variant is also matched exactly.
        self.assertIn("categorias_adicionales = 'V1.48131501'", where)
        # No unfenced substring clause: shorter fragments cannot match.
        self.assertNotIn("contains(categorias_adicionales, 'V148131501')", where)
        self.assertIn(
            "categorias_adicionales", params_map["$select"].split(",")
        )
        self.assertEqual(result["query"]["unspsc_scope"], "any")
        self.assertEqual(result["envelope"]["filters"]["unspsc_scope"], "any")
        self.assertTrue(any("exact additional-category tokens" in n for n in result["notes"]))

    def test_unspsc_any_scope_requires_code_and_rejects_unknown_scope(self):
        with self.assertRaises(ValueError):
            core.search_processes(unspsc_scope="any")
        with self.assertRaises(ValueError):
            core.search_processes(unspsc="48131501", unspsc_scope="secondary")

    def test_full_view_projection_excludes_supplier_pii(self):
        with mock.patch.object(
            core, "_http_get", return_value=([_process_row()], 200, PROCESS_URL)
        ) as http_get:
            result = core.search_processes(nit="890201222")
        _dataset_id, params = http_get.call_args.args
        selected = dict(params)["$select"].split(",")
        for field in ("id_del_proceso", "entidad", "nit_entidad", "precio_base", "urlproceso"):
            self.assertIn(field, selected)
        for forbidden in (
            "nit_del_proveedor_adjudicado",
            "nombre_del_proveedor",
            "codigoproveedor",
            "departamento_proveedor",
            "ciudad_proveedor",
        ):
            self.assertNotIn(forbidden, selected)
        self.assertEqual(result["query"]["view"], "full")

    def test_invalid_structured_filters_raise_value_error(self):
        invalid_calls = [
            {"unspsc": "8517150"},
            {"unspsc": "V1.851715000"},
            {"unspsc": "V1.85171500 - Servicios"},
            {"unspsc": "UNSPECIFIED"},
            {"unspsc": "８５１７１５００"},
            {"unspsc": 85171500},
            {"min_value": "1.000.000"},
            {"min_value": "1e6"},
            {"min_value": "-1"},
            {"min_value": "$1000"},
            {"max_value": "1,000"},
            {"min_value": "１０００"},
            {"min_value": "1000", "max_value": "999"},
            {"min_value": 1000},
            {"view": "summary"},
            {"view": None},
        ]
        for kwargs in invalid_calls:
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(ValueError):
                    core.search_processes(**kwargs)

    def test_pagination_uses_limit_plus_one_probe(self):
        rows = [_process_row(id_del_proceso=f"CO1.REQ.{i}") for i in range(21)]
        with mock.patch.object(
            core, "_http_get", return_value=(rows, 200, PROCESS_URL)
        ) as http_get:
            result = core.search_processes(limit=20, offset=0)
        _dataset_id, params = http_get.call_args.args
        self.assertEqual(dict(params)["$limit"], "21")
        self.assertEqual(dict(params)["$order"], "fecha_de_publicacion_del DESC, :id")
        self.assertEqual(result["count"], 20)
        self.assertTrue(result["envelope"]["has_more"])
        self.assertTrue(result["envelope"]["truncated"])
        self.assertEqual(result["envelope"]["next_offset"], 20)
        self.assertTrue(any("offset=20" in note for note in result["notes"]))

    def test_malformed_upstream_rows_raise_secoperror(self):
        malformed_payloads = (
            [1, 2, 3],
            [{"referencia_del_proceso": "SDS-SASI-007-2026"}],
            [{"id_del_proceso": None}],
            [{"id_del_proceso": "   "}],
        )
        for payload in malformed_payloads:
            with self.subTest(payload=payload):
                with mock.patch.object(
                    core, "_http_get", return_value=(payload, 200, PROCESS_URL)
                ):
                    with self.assertRaises(core.SecopError):
                        core.search_processes(nit="890201222")

    def test_empty_success_is_not_an_error(self):
        with mock.patch.object(
            core, "_http_get", return_value=([], 200, PROCESS_URL)
        ):
            result = core.search_processes(text="no-such-thing")
        self.assertTrue(result["ok"])
        self.assertEqual(result["count"], 0)
        self.assertEqual(result["items"], [])
        self.assertTrue(any("not an upstream failure" in n for n in result["notes"]))

    def test_invalid_arguments_raise_value_error(self):
        invalid_calls = [
            {"limit": 0},
            {"limit": 101},
            {"offset": -1},
            {"nit": "not-a-nit"},
            {"since": "01/02/2026"},
            {"since": "2026-02-01", "until": "2026-01-01"},
            {"since": "2026-01-01T00:00:00Z"},
            {"text": 123},
        ]
        for kwargs in invalid_calls:
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(ValueError):
                    core.search_processes(**kwargs)

    def test_control_characters_rejected(self):
        with self.assertRaises(ValueError):
            core.search_processes(text="bad\x00text")


class GetProcessTests(unittest.TestCase):
    def test_req_identifier_uses_id_del_proceso(self):
        with mock.patch.object(
            core, "_http_get", return_value=([_process_row()], 200, PROCESS_URL)
        ) as http_get:
            result = core.get_process("co1.req.11412469")
        _dataset_id, params = http_get.call_args.args
        where = dict(params)["$where"]
        self.assertEqual(where, "id_del_proceso = 'CO1.REQ.11412469'")
        self.assertEqual(result["kind"], "process_detail")
        self.assertEqual(result["query"]["variant"], "id_del_proceso")
        self.assertEqual(result["count"], 1)
        self.assertTrue(any("no single 'latest'" in n for n in result["notes"]))

    def test_ntc_identifier_uses_urlproceso_prefix_and_exact(self):
        with mock.patch.object(
            core, "_http_get", return_value=([_process_row()], 200, PROCESS_URL)
        ) as http_get:
            result = core.get_process("CO1.NTC.11310885")
        _dataset_id, params = http_get.call_args.args
        where = dict(params)["$where"]
        canonical = (
            "https://community.secop.gov.co/Public/Tendering/"
            "OpportunityDetail/Index?noticeUID=CO1.NTC.11310885"
        )
        self.assertIn(f"urlproceso = '{canonical}'", where)
        self.assertIn(f"urlproceso.url = '{canonical}'", where)
        self.assertIn(f"urlproceso.url like '{canonical}&%'", where)
        self.assertNotIn(f"urlproceso.url like '{canonical}%'", where)
        self.assertNotIn(f"like '%{canonical}", where)
        self.assertEqual(result["query"]["variant"], "notice_uid")
        self.assertTrue(any("zero result is not" in n for n in result["notes"]))

    def test_ntc_prefix_collision_is_filtered_locally(self):
        exact = _process_row()
        longer = _process_row(
            id_del_proceso="CO1.REQ.999999",
            urlproceso={
                "url": (
                    "https://community.secop.gov.co/Public/Tendering/"
                    "OpportunityDetail/Index?noticeUID=CO1.NTC.113108850"
                    "&isFromPublicArea=True"
                )
            },
        )
        with mock.patch.object(
            core, "_http_get", return_value=([longer, exact], 200, PROCESS_URL)
        ):
            result = core.get_process("CO1.NTC.11310885")
        self.assertEqual(result["count"], 1)
        self.assertEqual(result["items"][0]["id_del_proceso"], "CO1.REQ.11412469")
        self.assertTrue(
            any("Discarded 1 upstream row(s)" in n for n in result["notes"])
        )

    def test_row_notice_uid_extracts_exact_value(self):
        self.assertEqual(
            core._row_notice_uid(
                {
                    "urlproceso": {
                        "url": "https://example.test/x?noticeUID=CO1.NTC.1&x=2"
                    }
                }
            ),
            "CO1.NTC.1",
        )
        self.assertIsNone(core._row_notice_uid({"urlproceso": "https://example.test/x"}))
        self.assertIsNone(core._row_notice_uid({"urlproceso": None}))

    def test_plain_reference_expands_optional_phase_suffix(self):
        with mock.patch.object(
            core,
            "_http_get",
            return_value=(
                [
                    _process_row(fase="Presentación de oferta"),
                    _process_row(fase="Presentación de observaciones"),
                ],
                200,
                PROCESS_URL,
            ),
        ) as http_get:
            result = core.get_process("SDS-SASI-007-2026 (Presentación de oferta)")
        _dataset_id, params = http_get.call_args.args
        where = dict(params)["$where"]
        self.assertIn("referencia_del_proceso = 'SDS-SASI-007-2026'", where)
        self.assertIn("referencia_del_proceso like 'SDS-SASI-007-2026 (%'", where)
        self.assertEqual(result["query"]["base_reference"], "SDS-SASI-007-2026")
        self.assertEqual(result["count"], 2)

    def test_reference_with_nit_narrows_with_and(self):
        with mock.patch.object(
            core, "_http_get", return_value=([_process_row()], 200, PROCESS_URL)
        ) as http_get:
            core.get_process("SDS-SASI-007-2026", nit="890201222")
        _dataset_id, params = http_get.call_args.args
        where = dict(params)["$where"]
        self.assertIn("(referencia_del_proceso = 'SDS-SASI-007-2026'", where)
        self.assertIn("nit_entidad = '890201222'", where)
        self.assertIn(") AND nit_entidad", where)

    def test_underscore_reference_is_exact_only(self):
        with mock.patch.object(
            core, "_http_get", return_value=([], 200, PROCESS_URL)
        ) as http_get:
            result = core.get_process("REF_WITH_UNDERSCORE")
        _dataset_id, params = http_get.call_args.args
        where = dict(params)["$where"]
        self.assertEqual(where, "referencia_del_proceso = 'REF_WITH_UNDERSCORE'")
        self.assertTrue(any("underscore" in n for n in result["notes"]))

    def test_contract_identifier_is_rejected(self):
        with self.assertRaises(ValueError):
            core.get_process("CO1.PCCNTR.1984757")

    def test_invalid_reference_raises_value_error(self):
        for value in ("", "bad%reference", "a'b", "x" * 201):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    core.get_process(value)


class SearchContractsTests(unittest.TestCase):
    def test_bdos_and_pccntr_filters(self):
        with mock.patch.object(
            core, "_http_get", return_value=([_contract_row()], 200, CONTRACT_URL)
        ) as http_get:
            result = core.search_contracts(
                process_id="co1.bdos.1554307",
                contract_id="CO1.PCCNTR.1984757",
                nit="890399029",
                entity="GOBERNACION",
                limit=5,
                offset=2,
            )
        _dataset_id, params = http_get.call_args.args
        params_map = dict(params)
        where = params_map["$where"]
        self.assertIn("proceso_de_compra = 'CO1.BDOS.1554307'", where)
        self.assertIn("id_contrato = 'CO1.PCCNTR.1984757'", where)
        self.assertIn("nit_entidad = '890399029'", where)
        self.assertIn("contains(lower(nombre_entidad), 'gobernacion')", where)
        self.assertEqual(params_map["$limit"], "6")
        self.assertEqual(params_map["$offset"], "2")
        self.assertEqual(result["kind"], "contract_search")
        self.assertEqual(result["dataset_id"], "jbjy-vk9h")
        self.assertEqual(result["count"], 1)

    def test_structured_filters_and_compact_projection(self):
        row = _contract_row(
            ciudad="Bucaramanga",
            departamento="Santander",
            codigo_de_categoria_principal="V1.85171500",
            modalidad_de_contratacion="Contratación directa",
            estado_contrato="En ejecución",
            valor_del_contrato="235000000",
        )
        with mock.patch.object(
            core, "_http_get", return_value=([row], 200, CONTRACT_URL)
        ) as http_get:
            result = core.search_contracts(
                department="santander",
                municipality="bucaramanga",
                unspsc="85171500",
                modality="contratación directa",
                status="en ejecución",
                min_value="1000000",
                max_value="500000000",
                view="compact",
            )

        _dataset_id, params = http_get.call_args.args
        params_map = dict(params)
        where = params_map["$where"]
        self.assertIn("departamento = 'santander'", where)
        self.assertIn("lower(departamento) = lower('santander')", where)
        self.assertIn("ciudad = 'bucaramanga'", where)
        self.assertIn("lower(ciudad) = lower('bucaramanga')", where)
        self.assertIn("codigo_de_categoria_principal = 'V1.85171500'", where)
        self.assertIn("modalidad_de_contratacion = 'contratación directa'", where)
        self.assertIn("estado_contrato = 'en ejecución'", where)
        self.assertIn("valor_del_contrato >= 1000000", where)
        self.assertIn("valor_del_contrato <= 500000000", where)

        selected = params_map["$select"].split(",")
        for field in (
            "id_contrato",
            "proceso_de_compra",
            "estado_contrato",
            "valor_del_contrato",
            "fecha_de_firma",
            "urlproceso",
        ):
            self.assertIn(field, selected)
        for forbidden in (
            "documento_proveedor",
            "identificaci_n_representante_legal",
            "n_mero_de_cuenta",
            "nombre_del_banco",
            "nombre_ordenador_del_gasto",
            "n_mero_de_documento_ordenador_del_gasto",
        ):
            self.assertNotIn(forbidden, selected)

        self.assertEqual(result["query"]["department"], "santander")
        self.assertEqual(result["query"]["municipality"], "bucaramanga")
        self.assertEqual(result["query"]["unspsc"], "85171500")
        self.assertEqual(result["query"]["view"], "compact")
        self.assertEqual(result["envelope"]["view"], "compact")
        item = result["items"][0]
        for field in (
            "id_contrato",
            "proceso_de_compra",
            "estado_contrato",
            "valor_del_contrato",
            "fecha_de_firma",
            "urlproceso",
        ):
            self.assertIn(field, item)

    def test_invalid_view_and_amounts_raise_value_error(self):
        for kwargs in (
            {"view": "summary"},
            {"min_value": "1.000.000"},
            {"max_value": "5e6"},
            {"min_value": "-5"},
            {"min_value": "１０００"},
            {"min_value": "1000", "max_value": "999"},
        ):
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(ValueError):
                    core.search_contracts(**kwargs)

    def test_process_portfolio_id_correlates_to_contracts(self):
        with mock.patch.object(
            core, "_http_get", return_value=([_process_row()], 200, PROCESS_URL)
        ):
            process = core.search_processes(nit="890201222")
        bdos = process["items"][0]["id_del_portafolio"]
        self.assertTrue(bdos.startswith("CO1.BDOS."))
        with mock.patch.object(
            core,
            "_http_get",
            return_value=(
                [_contract_row(proceso_de_compra=bdos)],
                200,
                CONTRACT_URL,
            ),
        ):
            contracts = core.search_contracts(process_id=bdos)
        self.assertEqual(contracts["count"], 1)
        self.assertEqual(contracts["items"][0]["proceso_de_compra"], bdos)

    def test_contract_notes_are_not_duplicated(self):
        with mock.patch.object(
            core, "_http_get", return_value=([_contract_row()], 200, CONTRACT_URL)
        ):
            result = core.search_contracts(nit="890399029")
        privacy_hits = [
            n for n in result["notes"] if "Supplier document numbers" in n
        ]
        status_hits = [
            n for n in result["notes"] if "not a real-time determination" in n
        ]
        self.assertEqual(len(privacy_hits), 1)
        self.assertEqual(len(status_hits), 1)

    def test_wrong_process_prefix_is_rejected_explicitly(self):
        for process_id in ("CO1.REQ.11412469", "CO1.NTC.11310885", "890201222"):
            with self.subTest(process_id=process_id):
                with self.assertRaises(ValueError):
                    core.search_contracts(process_id=process_id)

    def test_wrong_contract_prefix_is_rejected_explicitly(self):
        for contract_id in ("CO1.REQ.11412469", "CO1.BDOS.1554307", "1984757"):
            with self.subTest(contract_id=contract_id):
                with self.assertRaises(ValueError):
                    core.search_contracts(contract_id=contract_id)

    def test_without_filters_returns_bounded_page(self):
        rows = [_contract_row(id_contrato=f"CO1.PCCNTR.{i}") for i in range(3)]
        with mock.patch.object(
            core, "_http_get", return_value=(rows, 200, CONTRACT_URL)
        ) as http_get:
            result = core.search_contracts(limit=2)
        _dataset_id, params = http_get.call_args.args
        self.assertEqual(dict(params)["$limit"], "3")
        self.assertEqual(dict(params)["$order"], "fecha_de_firma DESC, :id")
        self.assertEqual(result["count"], 2)
        self.assertTrue(result["envelope"]["has_more"])
        self.assertEqual(result["envelope"]["next_offset"], 2)

    def test_malformed_contract_rows_raise_secoperror(self):
        for payload in ([{"proceso_de_compra": "CO1.BDOS.1"}], ["not-a-row"]):
            with self.subTest(payload=payload):
                with mock.patch.object(
                    core, "_http_get", return_value=(payload, 200, CONTRACT_URL)
                ):
                    with self.assertRaises(core.SecopError):
                        core.search_contracts(nit="890399029")


class PrivacyTests(unittest.TestCase):
    def test_process_items_drop_supplier_and_personal_fields(self):
        row = _process_row(
            nit_del_proveedor_adjudicado="123456789",
            nombre_del_proveedor="JUAN PEREZ",
            codigoproveedor="P-1",
            hidden_raw="LEAK",
        )
        with mock.patch.object(
            core, "_http_get", return_value=([row], 200, PROCESS_URL)
        ):
            result = core.search_processes(nit="890201222")
        item = result["items"][0]
        for forbidden in (
            "nit_del_proveedor_adjudicado",
            "nombre_del_proveedor",
            "codigoproveedor",
            "hidden_raw",
        ):
            self.assertNotIn(forbidden, item)
        self.assertNotIn("123456789", json.dumps(item, ensure_ascii=False))

    def test_contract_items_drop_personal_ids_and_bank_fields(self):
        row = _contract_row(
            documento_proveedor="11706701",
            tipo_doc_proveedor="Cédula de Ciudadanía",
            identificaci_n_representante_legal="11706701",
            n_mero_de_cuenta="455062133",
            nombre_del_banco="Banco de Bogotá",
            nombre_ordenador_del_gasto="Rigoberto",
            n_mero_de_documento_ordenador_del_gasto="16844789",
        )
        with mock.patch.object(
            core, "_http_get", return_value=([row], 200, CONTRACT_URL)
        ):
            result = core.search_contracts(nit="890399029")
        item = result["items"][0]
        for forbidden in (
            "documento_proveedor",
            "identificaci_n_representante_legal",
            "n_mero_de_cuenta",
            "nombre_del_banco",
            "nombre_ordenador_del_gasto",
            "n_mero_de_documento_ordenador_del_gasto",
        ):
            self.assertNotIn(forbidden, item)
        dumped = json.dumps(item, ensure_ascii=False)
        for value in ("11706701", "455062133", "16844789"):
            self.assertNotIn(value, dumped)


class ResultUrlTests(unittest.TestCase):
    def test_safe_result_url_accepts_only_official_https(self):
        good = (
            "https://community.secop.gov.co/Public/Tendering/"
            "OpportunityDetail/Index?noticeUID=CO1.NTC.1"
        )
        self.assertEqual(core._safe_result_url(good), (good, False))
        self.assertEqual(
            core._safe_result_url({"url": good}), (good, False)
        )
        self.assertEqual(core._safe_result_url(None), (None, False))
        self.assertEqual(core._safe_result_url(""), (None, False))

        rejected = (
            "http://community.secop.gov.co/x",
            "https://evil.example/x",
            "https://community.secop.gov.co.evil.example/x",
            "https://user@community.secop.gov.co/x",
            "https://community.secop.gov.co:8443/x",
            "ftp://community.secop.gov.co/x",
            "//community.secop.gov.co/x",
            "not a url",
            "https://community.secop.gov.co/x\ninjected",
        )
        for value in rejected:
            with self.subTest(value=value):
                url, was_rejected = core._safe_result_url(value)
                self.assertIsNone(url)
                self.assertTrue(was_rejected)

    def test_process_non_official_url_is_omitted_with_note(self):
        row = _process_row(
            urlproceso={"url": "https://evil.example/notice?noticeUID=CO1.NTC.1"}
        )
        with mock.patch.object(
            core, "_http_get", return_value=([row], 200, PROCESS_URL)
        ):
            result = core.search_processes(nit="890201222")
        self.assertNotIn("urlproceso", result["items"][0])
        self.assertTrue(
            any("Omitted 1 result URL" in n for n in result["notes"])
        )
        self.assertNotIn("evil.example", json.dumps(result, ensure_ascii=False))

    def test_contract_non_official_url_is_omitted_with_note(self):
        row = _contract_row(urlproceso={"url": "http://community.secop.gov.co/x"})
        with mock.patch.object(
            core, "_http_get", return_value=([row], 200, CONTRACT_URL)
        ):
            result = core.search_contracts(nit="890399029")
        self.assertNotIn("urlproceso", result["items"][0])
        self.assertTrue(
            any("Omitted 1 result URL" in n for n in result["notes"])
        )


class HttpLayerTests(unittest.TestCase):
    def test_redirect_is_refused(self):
        handler = core._NoRedirect()
        with self.assertRaises(core.SecopError) as ctx:
            handler.redirect_request(
                None, None, 302, "Found", {}, "https://evil.example/"
            )
        self.assertEqual(ctx.exception.status, 302)
        self.assertIn("evil.example", json.dumps(ctx.exception.detail))

    def test_final_url_must_stay_on_official_host(self):
        core._verify_final_url(PROCESS_URL)
        for url in (
            "https://evil.example/resource/p6dx-8zbt.json",
            "http://www.datos.gov.co/resource/p6dx-8zbt.json",
            "https://www.datos.gov.co.evil.example/resource/p6dx-8zbt.json",
        ):
            with self.subTest(url=url):
                with self.assertRaises(core.SecopError):
                    core._verify_final_url(url)

    def test_http_get_uses_official_url_and_bounded_timeout(self):
        opener = _FakeOpener(_FakeResponse(body=b"[]"))
        with mock.patch.object(core, "_OPENER", opener), mock.patch.object(
            core, "_retry_pause"
        ) as pause:
            rows, status, final = core._http_get(
                "p6dx-8zbt", [("$limit", "1")]
            )
        self.assertEqual(rows, [])
        self.assertEqual(status, 200)
        self.assertEqual(final, PROCESS_URL)
        self.assertTrue(opener.last_request.full_url.startswith(PROCESS_URL))
        self.assertEqual(opener.last_timeout, core.HTTP_TIMEOUT_SECONDS)
        self.assertLessEqual(core.HTTP_TIMEOUT_SECONDS, 60)
        self.assertEqual(opener.calls, 1)
        pause.assert_not_called()

    def test_http_error_becomes_secoperror_with_detail(self):
        body = json.dumps({"message": "Invalid SoQL"}).encode()
        raw = io.BytesIO(body)
        exc = urllib.error.HTTPError(PROCESS_URL, 400, "Bad Request", {}, raw)
        opener = _FakeOpener(exc=exc)
        with mock.patch.object(core, "_OPENER", opener):
            with self.assertRaises(core.SecopError) as ctx:
                core._http_get("p6dx-8zbt", [])
        self.assertEqual(ctx.exception.status, 400)
        self.assertEqual(ctx.exception.dataset_id, "p6dx-8zbt")
        self.assertEqual(ctx.exception.detail["message"], "Invalid SoQL")
        self.assertIn("Invalid SoQL", str(ctx.exception))

    def test_http_get_rejects_non_dict_rows_when_identifier_required(self):
        for body in (b'[1,2,3]', b'[{"other":"x"}]', b'[{"id_del_proceso":""}]'):
            with self.subTest(body=body):
                opener = _FakeOpener(_FakeResponse(body=body))
                with mock.patch.object(core, "_OPENER", opener):
                    with self.assertRaises(core.SecopError):
                        core._http_get(
                            "p6dx-8zbt",
                            [],
                            required_identifier="id_del_proceso",
                        )

    def test_http_get_allows_empty_array_with_required_identifier(self):
        opener = _FakeOpener(_FakeResponse(body=b"[]"))
        with mock.patch.object(core, "_OPENER", opener):
            rows, status, _final = core._http_get(
                "p6dx-8zbt", [], required_identifier="id_del_proceso"
            )
        self.assertEqual(rows, [])
        self.assertEqual(status, 200)

    def test_invalid_json_becomes_secoperror(self):
        opener = _FakeOpener(_FakeResponse(body=b"not-json"))
        with mock.patch.object(core, "_OPENER", opener):
            with self.assertRaises(core.SecopError):
                core._http_get("p6dx-8zbt", [])

    def test_incomplete_http_read_becomes_secoperror(self):
        class _Broken(_FakeResponse):
            def read(self, size=-1):
                raise http.client.IncompleteRead(b"partial")

        opener = _FakeOpener(_Broken())
        with mock.patch.object(core, "_OPENER", opener), mock.patch.object(
            core, "_retry_pause"
        ) as pause:
            with self.assertRaises(core.SecopError):
                core._http_get("p6dx-8zbt", [])
        self.assertEqual(opener.calls, 2)
        pause.assert_called_once_with(core.HTTP_RETRY_DELAY_SECONDS)

    def test_json_object_error_envelope_becomes_secoperror(self):
        body = json.dumps({"message": "bad request", "errorCode": "x"}).encode()
        opener = _FakeOpener(_FakeResponse(body=body))
        with mock.patch.object(core, "_OPENER", opener):
            with self.assertRaises(core.SecopError) as ctx:
                core._http_get("p6dx-8zbt", [])
        self.assertIn("bad request", str(ctx.exception))

    def test_body_cap_is_enforced(self):
        opener = _FakeOpener(_FakeResponse(body=b"x" * 11))
        with mock.patch.object(core, "_OPENER", opener), mock.patch.object(
            core, "MAX_BODY_BYTES", 10
        ):
            with self.assertRaises(core.SecopError):
                core._http_get("p6dx-8zbt", [])

    def test_app_token_is_optional_and_sent_when_present(self):
        opener = _FakeOpener(_FakeResponse(body=b"[]"))
        with mock.patch.object(core, "_OPENER", opener), mock.patch.dict(
            core.os.environ, {"SECOP_SOCRATA_APP_TOKEN": "secret-token"}
        ):
            core._http_get("p6dx-8zbt", [])
        self.assertEqual(
            opener.last_request.get_header("X-app-token"), "secret-token"
        )

        opener = _FakeOpener(_FakeResponse(body=b"[]"))
        with mock.patch.object(core, "_OPENER", opener), mock.patch.dict(
            core.os.environ, {}, clear=True
        ):
            core._http_get("p6dx-8zbt", [])
        self.assertIsNone(opener.last_request.get_header("X-app-token"))


class RetryTests(unittest.TestCase):
    """Bounded single-retry behaviour for transient Socrata GET failures."""

    def test_retry_policy_is_bounded_and_deterministic(self):
        self.assertEqual(core.HTTP_RETRY_ATTEMPTS, 1)
        self.assertGreater(core.HTTP_RETRY_DELAY_SECONDS, 0)
        self.assertLessEqual(core.HTTP_RETRY_DELAY_SECONDS, 2)
        with mock.patch.object(core.time, "sleep") as sleep:
            core._retry_pause(core.HTTP_RETRY_DELAY_SECONDS)
        sleep.assert_called_once_with(core.HTTP_RETRY_DELAY_SECONDS)

    def test_transient_timeout_recovers_after_one_retry(self):
        opener = _ScriptedOpener(
            [TimeoutError("timed out"), _FakeResponse(body=b"[]")]
        )
        with mock.patch.object(core, "_OPENER", opener), mock.patch.object(
            core, "_retry_pause"
        ) as pause:
            rows, status, final = core._http_get("p6dx-8zbt", [])
        self.assertEqual(rows, [])
        self.assertEqual(status, 200)
        self.assertEqual(final, PROCESS_URL)
        self.assertEqual(opener.calls, 2)
        self.assertEqual(opener.timeouts, [core.HTTP_TIMEOUT_SECONDS] * 2)
        pause.assert_called_once_with(core.HTTP_RETRY_DELAY_SECONDS)

    def test_transient_gateway_errors_recover_after_one_retry(self):
        for code in (502, 503, 504):
            with self.subTest(code=code):
                opener = _ScriptedOpener(
                    [
                        _http_error(code, b'{"message": "busy"}'),
                        _FakeResponse(body=b"[]"),
                    ]
                )
                with mock.patch.object(
                    core, "_OPENER", opener
                ), mock.patch.object(core, "_retry_pause") as pause:
                    rows, _status, _final = core._http_get("p6dx-8zbt", [])
                self.assertEqual(rows, [])
                self.assertEqual(opener.calls, 2)
                pause.assert_called_once_with(core.HTTP_RETRY_DELAY_SECONDS)

    def test_incomplete_read_recovers_after_one_retry(self):
        class _Broken(_FakeResponse):
            def read(self, size=-1):
                raise http.client.IncompleteRead(b"partial")

        opener = _ScriptedOpener([_Broken(), _FakeResponse(body=b"[]")])
        with mock.patch.object(core, "_OPENER", opener), mock.patch.object(
            core, "_retry_pause"
        ) as pause:
            rows, _status, _final = core._http_get("p6dx-8zbt", [])
        self.assertEqual(rows, [])
        self.assertEqual(opener.calls, 2)
        pause.assert_called_once_with(core.HTTP_RETRY_DELAY_SECONDS)

    def test_connection_url_error_recovers_after_one_retry(self):
        opener = _ScriptedOpener(
            [
                urllib.error.URLError(ConnectionResetError("reset by peer")),
                _FakeResponse(body=b"[]"),
            ]
        )
        with mock.patch.object(core, "_OPENER", opener), mock.patch.object(
            core, "_retry_pause"
        ) as pause:
            rows, _status, _final = core._http_get("p6dx-8zbt", [])
        self.assertEqual(rows, [])
        self.assertEqual(opener.calls, 2)
        pause.assert_called_once_with(core.HTTP_RETRY_DELAY_SECONDS)

    def test_retry_budget_stops_after_one_extra_attempt(self):
        opener = _ScriptedOpener(
            [
                urllib.error.URLError(TimeoutError("timed out")),
                urllib.error.URLError(TimeoutError("timed out")),
            ]
        )
        with mock.patch.object(core, "_OPENER", opener), mock.patch.object(
            core, "_retry_pause"
        ) as pause:
            with self.assertRaises(core.SecopError) as ctx:
                core._http_get("p6dx-8zbt", [])
        self.assertEqual(opener.calls, 2)
        pause.assert_called_once_with(core.HTTP_RETRY_DELAY_SECONDS)
        self.assertEqual(ctx.exception.dataset_id, "p6dx-8zbt")
        self.assertIsNone(ctx.exception.status)

    def test_exhausted_retry_preserves_http_status(self):
        opener = _ScriptedOpener([_http_error(503), _http_error(503)])
        with mock.patch.object(core, "_OPENER", opener), mock.patch.object(
            core, "_retry_pause"
        ) as pause:
            with self.assertRaises(core.SecopError) as ctx:
                core._http_get("p6dx-8zbt", [])
        self.assertEqual(opener.calls, 2)
        pause.assert_called_once_with(core.HTTP_RETRY_DELAY_SECONDS)
        self.assertEqual(ctx.exception.status, 503)
        self.assertEqual(ctx.exception.dataset_id, "p6dx-8zbt")

    def test_permanent_http_errors_are_not_retried(self):
        for code in (400, 401, 403, 404, 409, 429, 500):
            with self.subTest(code=code):
                opener = _ScriptedOpener(
                    [_http_error(code, b'{"message": "rejected"}')]
                )
                with mock.patch.object(
                    core, "_OPENER", opener
                ), mock.patch.object(core, "_retry_pause") as pause:
                    with self.assertRaises(core.SecopError) as ctx:
                        core._http_get("p6dx-8zbt", [])
                self.assertEqual(opener.calls, 1)
                pause.assert_not_called()
                self.assertEqual(ctx.exception.status, code)
                if code == 429:
                    self.assertIn("wait", str(ctx.exception))

    def test_tls_failures_are_not_retried(self):
        reasons = (
            ssl.SSLCertVerificationError("certificate verify failed"),
            ssl.SSLError("handshake failure"),
        )
        for reason in reasons:
            with self.subTest(reason=type(reason).__name__):
                opener = _ScriptedOpener([urllib.error.URLError(reason)])
                with mock.patch.object(
                    core, "_OPENER", opener
                ), mock.patch.object(core, "_retry_pause") as pause:
                    with self.assertRaises(core.SecopError):
                        core._http_get("p6dx-8zbt", [])
                self.assertEqual(opener.calls, 1)
                pause.assert_not_called()

        opener = _ScriptedOpener([ssl.SSLError("bad record mac")])
        with mock.patch.object(core, "_OPENER", opener), mock.patch.object(
            core, "_retry_pause"
        ) as pause:
            with self.assertRaises(core.SecopError):
                core._http_get("p6dx-8zbt", [])
        self.assertEqual(opener.calls, 1)
        pause.assert_not_called()

    def test_schema_size_and_json_errors_are_not_retried(self):
        payloads = (
            b"not-json",
            b'{"message": "object envelope"}',
            b"[1,2,3]",
            b'[{"other": "x"}]',
            b"x" * 11,
        )
        for body in payloads:
            with self.subTest(body=body[:20]):
                opener = _ScriptedOpener([_FakeResponse(body=body)])
                with mock.patch.object(
                    core, "_OPENER", opener
                ), mock.patch.object(
                    core, "_retry_pause"
                ) as pause, mock.patch.object(core, "MAX_BODY_BYTES", 10):
                    with self.assertRaises(core.SecopError):
                        core._http_get(
                            "p6dx-8zbt",
                            [],
                            required_identifier="id_del_proceso",
                        )
                self.assertEqual(opener.calls, 1)
                pause.assert_not_called()

    def test_redirect_and_final_url_guard_are_not_retried(self):
        cases = (
            core.SecopError("Refusing HTTP redirect", status=302),
            _FakeResponse(body=b"[]", url="https://evil.example/x"),
        )
        for outcome in cases:
            with self.subTest(outcome=type(outcome).__name__):
                opener = _ScriptedOpener([outcome])
                with mock.patch.object(
                    core, "_OPENER", opener
                ), mock.patch.object(core, "_retry_pause") as pause:
                    with self.assertRaises(core.SecopError):
                        core._http_get("p6dx-8zbt", [])
                self.assertEqual(opener.calls, 1)
                pause.assert_not_called()

    def test_invalid_filters_never_reach_the_network(self):
        opener = _ScriptedOpener([])
        with mock.patch.object(core, "_OPENER", opener), mock.patch.object(
            core, "_retry_pause"
        ) as pause:
            with self.assertRaises(ValueError):
                core.search_processes(min_value="1e6")
        self.assertEqual(opener.calls, 0)
        pause.assert_not_called()


class DateBoundTests(unittest.TestCase):
    def test_date_only_bounds(self):
        self.assertEqual(
            core._normalize_bound("2026-01-02", "since", end_of_day=False),
            "2026-01-02T00:00:00",
        )
        self.assertEqual(
            core._normalize_bound("2026-01-02", "until", end_of_day=True),
            "2026-01-02T23:59:59.999",
        )
        # The final millisecond-resolution second is included.
        end = core._normalize_bound("2026-01-02", "until", end_of_day=True)
        self.assertLess("2026-01-02T23:59:59.500", end)
        self.assertLess("2026-01-02T23:59:59", end)

    def test_naive_datetime_is_preserved(self):
        self.assertEqual(
            core._normalize_bound(
                "2026-01-02 03:04:05", "since", end_of_day=False
            ),
            "2026-01-02T03:04:05",
        )

    def test_timezone_values_are_rejected_not_reinterpreted(self):
        for value in (
            "2026-01-02T00:00:00Z",
            "2026-01-02T00:00:00-05:00",
            "2026-01-02T00:00:00+0500",
        ):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    core._normalize_bound(value, "since", end_of_day=False)

    def test_invalid_calendar_date_rejected(self):
        with self.assertRaises(ValueError):
            core._normalize_bound("2026-02-30", "since", end_of_day=False)


if __name__ == "__main__":
    unittest.main()
