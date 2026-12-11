"""Offline stdlib unittest coverage for ``secop_colombia.research``.

Run from the repository root:

    python -m unittest tests.test_research -v

No network access is used. The core HTTP layer and the existing contract search
are replaced with local canned sources.
"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from secop_colombia import core, research  # noqa: E402

OFFICIAL_URL = (
    "https://community.secop.gov.co/Public/Tendering/"
    "ContractNoticeManagement/Index?noticeUID=CO1.NTC.1"
)
ATTACHMENT_URL = (
    "https://community.secop.gov.co/Public/Archive/RetrieveFile/Index"
    "?DocumentId=761617072&InCommunity=False&InPaymentGateway=False"
    "&DocUniqueIdentifier="
)


def _paa_row(**overrides):
    row = {
        "id": "MarketplaceCO1",
        "identificador_unico": "CO1.APP.1",
        "descripcion": "CONTRATAR EL SERVICIO DE ASEO",
        "nit_entidad": "890201222",
        "nombre_entidad": "MUNICIPIO DE BUCARAMANGA",
        "annio": "2026",
        "categorias_unspsc": "76111500",
        "fecha_esperada_de_inicio": "Marzo",
        "fecha_esperada_de_recepcion": "Abril",
        "valor_total_esperado": "40000000",
        "valor_esperado_de_presupuesto": "30000000",
        "version_del_paa": "3",
        "fecha_version": "2026-01-15T00:00:00.000",
        "procesos_relacionados": "SDS-SASI-007-2026",
        "url_proceso": {"url": OFFICIAL_URL},
        "nombre_del_contacto": "ANA PEREZ",
        "telefono_del_contacto": "3001234567",
        "correo_del_contacto": "ana@example.test",
    }
    row.update(overrides)
    return row


def _contract_row(**overrides):
    row = {
        "id_contrato": "CO1.PCCNTR.8720065",
        "proceso_de_compra": "CO1.BDOS.9163847",
        "referencia_del_contrato": "SDS-CS-345-2025",
        "estado_contrato": "Modificado",
        "valor_del_contrato": "375000000",
        "fecha_de_firma": "2025-12-19T17:42:05.015",
        "descripcion_del_proceso": "FREE TEXT BASE SHOULD NOT LEAK",
        "objeto_del_contrato": "OBJECT TEXT BASE SHOULD NOT LEAK",
    }
    row.update(overrides)
    return row


def _process_row(**overrides):
    row = {
        "id_del_proceso": "CO1.REQ.9419856",
        "id_contrato": "CO1.PCCNTR.8720065",
        "referencia_del_proceso": "SDS-SASI-008-2025 (Presentación de oferta)",
        "fase": "Presentación de oferta",
        "estado_del_procedimiento": "Seleccionado",
        "precio_base": "250000000",
        "valor_total_adjudicacion": "250000000",
    }
    row.update(overrides)
    return row


def _modification_row(**overrides):
    row = {
        "id_contrato": "CO1.PCCNTR.8720065",
        "identificador_modificacion": "CO1.CTRMOD.1",
        "numero_version": "2",
        "fecha_de_aprobacion": "2026-02-01T00:00:00.000",
        "fecha_creacion": "2026-02-01T00:00:00.000",
        "fecha_version": "2026-02-01T00:00:00.000",
        "valor_modificacion": "25000000",
        "dias_extendidos": "30",
        "estado_modificacion": "Aprobada",
        "version_anterior_del_contrato": "1",
        "descripcion": "FREE TEXT SHOULD NOT LEAK",
        "proposito_modificacion": "PURPOSE SHOULD NOT LEAK",
    }
    row.update(overrides)
    return row


def _addition_row(**overrides):
    row = {
        "identificador": "CO1.CTRMOD.2",
        "id_contrato": "CO1.PCCNTR.8720065",
        "tipo": "Adicion en el valor",
        "fecharegistro": "2026-03-01T00:00:00.000",
        "descripcion": "ADDITION FREE TEXT SHOULD NOT LEAK",
    }
    row.update(overrides)
    return row


def _attachment_row(**overrides):
    row = {
        "n_mero_de_contrato": "CO1.PCCNTR.8720065",
        "id_documento": "761617072",
        "extensi_n": "pdf",
        "tamanno_archivo": "246247",
        "url_descarga_documento": {"url": ATTACHMENT_URL},
        "nombre_archivo": "CEDULA_123456.pdf",
        "descripci_n": "PERSONAL DESCRIPTION SHOULD NOT LEAK",
    }
    row.update(overrides)
    return row


class _Router:
    """Deterministic fake for ``core._http_get`` keyed by dataset id."""

    def __init__(self, mapping):
        self.mapping = mapping
        self.calls = []

    def __call__(self, dataset_id, params, *, required_identifier=None):
        self.calls.append(
            {
                "dataset_id": dataset_id,
                "params": list(params),
                "required_identifier": required_identifier,
            }
        )
        value = self.mapping[dataset_id]
        if isinstance(value, BaseException):
            raise value
        if callable(value):
            return value(dataset_id, params, required_identifier)
        return (
            list(value),
            200,
            f"https://www.datos.gov.co/resource/{dataset_id}.json",
        )


def _base_result(items):
    return {
        "ok": True,
        "kind": "contract_search",
        "dataset_id": "jbjy-vk9h",
        "dataset_name": "SECOP II - Contratos Electrónicos",
        "source": {
            "dataset_id": "jbjy-vk9h",
            "name": "SECOP II - Contratos Electrónicos",
            "api_url": "https://www.datos.gov.co/resource/jbjy-vk9h.json",
            "dataset_url": "https://www.datos.gov.co/d/jbjy-vk9h",
            "attribution": "CCE",
            "license": "CC BY-SA 4.0",
            "license_url": "https://creativecommons.org/licenses/by-sa/4.0/",
        },
        "retrieved_at": "2026-12-10T00:00:00Z",
        "query": {},
        "count": len(items),
        "items": list(items),
        "envelope": {"truncated": False},
        "notes": [],
    }


def _history_router(**overrides):
    mapping = {
        "p6dx-8zbt": [_process_row()],
        "u8cx-r425": [_modification_row()],
        "cb9c-h8sn": [_addition_row()],
        "dmgg-8hin": [_attachment_row()],
    }
    mapping.update(overrides)
    return _Router(mapping)


class ResearchSourcesTests(unittest.TestCase):
    def test_catalogue_is_offline_and_complete(self):
        with mock.patch.object(
            core, "_http_get", side_effect=AssertionError("network used")
        ):
            items = research.research_sources()
        self.assertIsInstance(items, list)
        by_key = {item["key"]: item for item in items}
        self.assertEqual(
            set(by_key),
            {
                "paa",
                "contracts",
                "contract_process",
                "contract_modifications",
                "contract_additions",
                "contract_execution",
                "attachments_2026",
            },
        )
        required = {
            "key",
            "dataset_id",
            "name",
            "api_url",
            "dataset_url",
            "attribution",
            "license",
            "license_url",
            "query_lane",
        }
        for item in items:
            with self.subTest(key=item["key"]):
                self.assertTrue(required <= set(item))
                self.assertIsInstance(item["query_lane"], bool)
        self.assertEqual(by_key["paa"]["dataset_id"], "9sue-ezhx")
        self.assertEqual(by_key["paa"]["year_min"], 2000)
        self.assertEqual(by_key["paa"]["year_max"], 2100)
        self.assertTrue(by_key["attachments_2026"]["query_lane"])
        self.assertFalse(by_key["contract_execution"]["query_lane"])
        self.assertTrue(by_key["contract_execution"]["manual_only"])


class PaaSearchTests(unittest.TestCase):
    def test_requires_some_filter(self):
        with self.assertRaises(ValueError):
            research.search_paa()

    def test_builds_safe_filters_and_projects_safe_fields(self):
        router = _Router({"9sue-ezhx": [_paa_row()]})
        with mock.patch.object(core, "_http_get", router):
            result = research.search_paa(
                text="aseo",
                entity="MUNICIPIO",
                nit="890201222-1",
                year=2026,
                limit=10,
                offset=0,
            )
        self.assertTrue(result["ok"])
        self.assertEqual(result["kind"], "paa_search")
        self.assertEqual(result["dataset_id"], "9sue-ezhx")
        self.assertEqual(result["count"], 1)
        self.assertEqual(router.calls[0]["required_identifier"], "id")
        params = dict(router.calls[0]["params"])
        where = params["$where"]
        self.assertIn("contains(lower(descripcion), 'aseo')", where)
        self.assertIn("contains(lower(nombre_entidad), 'municipio')", where)
        self.assertIn("nit_entidad = '890201222'", where)
        self.assertIn("annio = 2026", where)
        self.assertEqual(params["$limit"], "11")
        self.assertEqual(params["$offset"], "0")
        select = params["$select"]
        for forbidden in (
            "nombre_del_contacto",
            "telefono_del_contacto",
            "correo_del_contacto",
        ):
            self.assertNotIn(forbidden, select)
        item = result["items"][0]
        self.assertEqual(item["annio"], 2026)
        self.assertEqual(item["version_del_paa"], 3)
        self.assertEqual(item["valor_total_esperado"], "40000000")
        self.assertEqual(item["valor_esperado_de_presupuesto"], "30000000")
        self.assertIsInstance(item["url_proceso"], str)
        for forbidden in (
            "nombre_del_contacto",
            "telefono_del_contacto",
            "correo_del_contacto",
        ):
            self.assertNotIn(forbidden, item)
        dumped = json.dumps(result, ensure_ascii=False)
        for value in ("ANA PEREZ", "3001234567", "ana@example.test"):
            self.assertNotIn(value, dumped)
        notes = " ".join(result["notes"])
        self.assertIn("planning information", notes)
        self.assertIn("month text", notes)
        self.assertIn("never sums", notes)
        self.assertIn("check-digit", notes)

    def test_rejected_paa_url_is_removed_entirely(self):
        bad_urls = (
            "https://evil.example/x",
            "http://community.secop.gov.co/x",
            "https://user@community.secop.gov.co/x",
        )
        for bad in bad_urls:
            with self.subTest(bad=bad):
                router = _Router(
                    {"9sue-ezhx": [_paa_row(url_proceso={"url": bad})]}
                )
                with mock.patch.object(core, "_http_get", router):
                    result = research.search_paa(nit="890201222", limit=5)
                item = result["items"][0]
                self.assertNotIn("url_proceso", item)
                self.assertNotIn(bad, json.dumps(result, ensure_ascii=False))
                self.assertTrue(
                    any("Omitted 1 url_proceso" in note for note in result["notes"])
                )

    def test_unspsc_exact_membership_avoids_substring_collisions(self):
        rows = [
            _paa_row(id="a", categorias_unspsc="76111500"),
            _paa_row(id="b", categorias_unspsc="176111500"),
            _paa_row(id="c", categorias_unspsc="761115001"),
            _paa_row(id="d", categorias_unspsc="7611150"),
        ]
        router = _Router({"9sue-ezhx": rows})
        with mock.patch.object(core, "_http_get", router):
            result = research.search_paa(unspsc="V1.76111500", limit=10)
        self.assertEqual(result["count"], 1)
        self.assertEqual(result["items"][0]["id"], "a")
        self.assertEqual(result["query"]["unspsc"], "76111500")
        self.assertEqual(result["query"]["unspsc_mode"], "exact")
        where = dict(router.calls[0]["params"])["$where"]
        self.assertIn("contains(categorias_unspsc, '76111500')", where)

    def test_unspsc_v1_without_dot_and_family_prefix(self):
        rows = [
            _paa_row(id="a", categorias_unspsc="72101500"),
            _paa_row(id="b", categorias_unspsc="76111500"),
            _paa_row(id="c", categorias_unspsc="V172101501"),
            _paa_row(id="d", categorias_unspsc="V1.72101502 | V1.76111500"),
            _paa_row(id="e", categorias_unspsc="721015000"),
        ]
        router = _Router({"9sue-ezhx": rows})
        with mock.patch.object(core, "_http_get", router):
            result = research.search_paa(unspsc="V172", limit=10)
        self.assertEqual([item["id"] for item in result["items"]], ["a", "c", "d"])
        self.assertEqual(result["query"]["unspsc"], "72")
        self.assertEqual(result["query"]["unspsc_mode"], "family_prefix")

    def test_unspsc_rejects_non_ascii_and_malformed_values(self):
        for value in ("٧٢", "V1.", "123456789", "72.1015", "72a"):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    research.search_paa(unspsc=value)

    def test_bounded_scan_reports_page_cap_indeterminate(self):
        def page(dataset_id, params, required_identifier):
            return (
                [
                    _paa_row(id=f"raw{i}", categorias_unspsc="11111111")
                    for i in range(core.MAX_LIMIT)
                ],
                200,
                "https://www.datos.gov.co/resource/9sue-ezhx.json",
            )

        router = _Router({"9sue-ezhx": page})
        with mock.patch.object(core, "_http_get", router):
            result = research.search_paa(unspsc="76111500", limit=10)
        self.assertEqual(len(router.calls), research._PAA_MAX_PAGES)
        self.assertEqual(result["count"], 0)
        self.assertTrue(result["envelope"]["scan_truncated"])
        self.assertTrue(result["envelope"]["truncated"])
        self.assertFalse(result["envelope"]["scan_exhausted"])
        self.assertTrue(
            any("page cap" in note or "bounded scan" in note for note in result["notes"])
        )
        self.assertTrue(
            any("not a confirmed empty result" in note for note in result["notes"])
        )

    def test_bounded_scan_reports_exhausted_empty(self):
        calls = {"n": 0}

        def page(dataset_id, params, required_identifier):
            calls["n"] += 1
            if calls["n"] == 1:
                rows = [
                    _paa_row(id=f"raw{i}", categorias_unspsc="11111111")
                    for i in range(research._PAA_PAGE_SIZE)
                ]
            else:
                rows = [
                    _paa_row(id=f"tail{i}", categorias_unspsc="11111111")
                    for i in range(3)
                ]
            return (
                rows,
                200,
                "https://www.datos.gov.co/resource/9sue-ezhx.json",
            )

        router = _Router({"9sue-ezhx": page})
        with mock.patch.object(core, "_http_get", router):
            result = research.search_paa(unspsc="76111500", limit=10)
        self.assertEqual(len(router.calls), 2)
        self.assertEqual(result["count"], 0)
        self.assertFalse(result["envelope"]["scan_truncated"])
        self.assertTrue(result["envelope"]["scan_exhausted"])
        self.assertTrue(
            any("not an upstream failure" in note for note in result["notes"])
        )

    def test_filtered_offset_beyond_bounded_scan_is_rejected(self):
        with self.assertRaises(ValueError):
            research.search_paa(
                unspsc="76111500",
                offset=research._PAA_MAX_SCAN_ROWS,
            )

    def test_pagination_uses_limit_plus_one_probe(self):
        rows = [_paa_row(id=f"row{i}") for i in range(3)]

        def page(dataset_id, params, required_identifier):
            query = dict(params)
            start = int(query["$offset"])
            end = start + int(query["$limit"])
            return (
                rows[start:end], 200, "https://www.datos.gov.co/resource/9sue-ezhx.json"
            )

        router = _Router({"9sue-ezhx": page})
        with mock.patch.object(core, "_http_get", router):
            result = research.search_paa(nit="890201222", limit=2)
            last = research.search_paa(
                nit="890201222", limit=2, offset=result["envelope"]["next_offset"]
            )
        self.assertEqual(result["count"], 2)
        self.assertTrue(result["envelope"]["has_more"])
        self.assertFalse(result["envelope"]["scan_exhausted"])
        self.assertEqual(result["envelope"]["next_offset"], 2)
        self.assertEqual(dict(router.calls[0]["params"])["$limit"], "3")
        self.assertTrue(any("offset=2" in note for note in result["notes"]))
        self.assertEqual(last["count"], 1)
        self.assertFalse(last["envelope"]["has_more"])
        self.assertTrue(last["envelope"]["scan_exhausted"])
        self.assertIsNone(last["envelope"]["next_offset"])

    def test_unspsc_short_source_page_can_still_have_more_matches(self):
        rows = [_paa_row(id=f"row{i}", categorias_unspsc="76111500") for i in range(3)]
        router = _Router({"9sue-ezhx": rows})
        with mock.patch.object(core, "_http_get", router):
            result = research.search_paa(unspsc="76111500", limit=2)
        self.assertEqual(result["count"], 2)
        self.assertTrue(result["envelope"]["has_more"])
        self.assertEqual(result["envelope"]["next_offset"], 2)
        self.assertTrue(result["envelope"]["scan_exhausted"])
        self.assertFalse(result["envelope"]["scan_truncated"])

    def test_empty_success_is_not_an_error(self):
        router = _Router({"9sue-ezhx": []})
        with mock.patch.object(core, "_http_get", router):
            result = research.search_paa(nit="890201222")
        self.assertTrue(result["ok"])
        self.assertEqual(result["count"], 0)
        self.assertTrue(result["envelope"]["scan_exhausted"])
        self.assertEqual(result["envelope"]["scanned_rows"], 0)
        self.assertTrue(
            any("not an upstream failure" in note for note in result["notes"])
        )

    def test_upstream_failure_is_not_returned_as_empty(self):
        failure = core.SecopError("Network failure", dataset_id="9sue-ezhx")
        for filters in ({"year": 2027}, {"year": 2027, "unspsc": "85171500"}):
            with self.subTest(filters=filters):
                with mock.patch.object(core, "_http_get", side_effect=failure):
                    with self.assertRaises(core.SecopError) as caught:
                        research.search_paa(**filters)
                self.assertEqual(caught.exception.dataset_id, "9sue-ezhx")

    def test_year_only_is_allowed_and_flagged_broad(self):
        router = _Router({"9sue-ezhx": []})
        with mock.patch.object(core, "_http_get", router):
            result = research.search_paa(year=2026)
        self.assertTrue(result["ok"])
        self.assertTrue(
            any("year-only" in note for note in result["notes"])
        )
        self.assertIn("annio = 2026", dict(router.calls[0]["params"])["$where"])

    def test_invalid_arguments_raise_value_error(self):
        for kwargs in (
            {"limit": 0},
            {"limit": 101},
            {"offset": -1},
            {"year": 1999},
            {"year": 2101},
            {"text": 123},
        ):
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(ValueError):
                    research.search_paa(**kwargs)


class ContractHistoryTests(unittest.TestCase):
    def test_full_history_reports_each_source_and_projects_safely(self):
        router = _history_router()
        with mock.patch.object(
            core, "search_contracts", return_value=_base_result([_contract_row()])
        ), mock.patch.object(core, "_http_get", router):
            result = research.get_contract_history(
                "co1.pccntr.8720065", limit=5
            )
        self.assertTrue(result["ok"])
        self.assertFalse(result["envelope"]["partial"])
        self.assertEqual(result["kind"], "contract_history")
        self.assertEqual(result["query"]["contract_id"], "CO1.PCCNTR.8720065")
        statuses = {
            key: entry["status"] for key, entry in result["sources"].items()
        }
        self.assertEqual(
            statuses,
            {
                "contracts": "present",
                "contract_process": "present",
                "contract_modifications": "present",
                "contract_additions": "present",
                "attachments_2026": "present",
            },
        )
        self.assertEqual(result["count"], 1)
        base_item = result["items"][0]
        self.assertEqual(base_item["id_contrato"], "CO1.PCCNTR.8720065")
        self.assertNotIn("descripcion_del_proceso", base_item)
        self.assertNotIn("objeto_del_contrato", base_item)
        self.assertNotIn(
            "FREE TEXT BASE SHOULD NOT LEAK",
            json.dumps(result, ensure_ascii=False),
        )
        process = result["sources"]["contract_process"]["items"][0]
        self.assertEqual(process["precio_base"], "250000000")
        self.assertEqual(process["valor_total_adjudicacion"], "250000000")
        self.assertEqual(process["fase"], "Presentación de oferta")
        modification = result["sources"]["contract_modifications"]["items"][0]
        self.assertEqual(modification["valor_modificacion"], "25000000")
        self.assertEqual(modification["dias_extendidos"], "30")
        self.assertNotIn("descripcion", modification)
        self.assertNotIn("proposito_modificacion", modification)
        addition = result["sources"]["contract_additions"]["items"][0]
        self.assertEqual(addition["tipo"], "Adicion en el valor")
        self.assertNotIn("descripcion", addition)
        attachment = result["sources"]["attachments_2026"]["items"][0]
        self.assertEqual(attachment["n_mero_de_contrato"], "CO1.PCCNTR.8720065")
        self.assertEqual(attachment["id_documento"], "761617072")
        self.assertEqual(attachment["tamanno_archivo"], "246247")
        self.assertIsInstance(attachment["url_descarga_documento"], str)
        self.assertNotIn("nombre_archivo", attachment)
        self.assertNotIn("descripci_n", attachment)
        dumped = json.dumps(result, ensure_ascii=False)
        for forbidden in (
            "FREE TEXT SHOULD NOT LEAK",
            "PURPOSE SHOULD NOT LEAK",
            "ADDITION FREE TEXT SHOULD NOT LEAK",
            "CEDULA_123456",
            "PERSONAL DESCRIPTION SHOULD NOT LEAK",
        ):
            self.assertNotIn(forbidden, dumped)
        notes = " ".join(result["notes"])
        self.assertIn("not summed", notes)
        self.assertIn("2026 index only", notes)
        self.assertIn("Absence of 2026 rows is not evidence", notes)
        self.assertIn("exact n_mero_de_contrato", notes)
        for call in router.calls:
            params = dict(call["params"])
            if call["dataset_id"] == "dmgg-8hin":
                self.assertIn(
                    "n_mero_de_contrato = 'CO1.PCCNTR.8720065'",
                    params["$where"],
                )
                self.assertEqual(call["required_identifier"], "n_mero_de_contrato")
                self.assertNotIn("nombre_archivo", params["$select"])
            else:
                self.assertIn(
                    "id_contrato = 'CO1.PCCNTR.8720065'",
                    params["$where"],
                )
                self.assertEqual(call["required_identifier"], "id_contrato")
            self.assertNotIn("proposito_modificacion", params["$select"])

    def test_base_requests_compact_view_and_projects_narrow_fields(self):
        router = _history_router()
        with mock.patch.object(
            core, "search_contracts", return_value=_base_result([_contract_row()])
        ) as search, mock.patch.object(core, "_http_get", router):
            result = research.get_contract_history("CO1.PCCNTR.8720065", limit=5)
        search.assert_called_once_with(
            contract_id="CO1.PCCNTR.8720065",
            limit=1,
            view="compact",
        )
        base_item = result["items"][0]
        self.assertTrue(set(base_item) <= set(research._BASE_FIELDS))
        self.assertNotIn("descripcion_del_proceso", base_item)
        self.assertNotIn("objeto_del_contrato", base_item)

    def test_compact_view_sends_narrow_select_with_mocked_transport(self):
        calls = []

        def fake_http_get(dataset_id, params, *, required_identifier=None):
            calls.append(
                {
                    "dataset_id": dataset_id,
                    "params": dict(params),
                    "required_identifier": required_identifier,
                }
            )
            return (
                [_contract_row()],
                200,
                "https://www.datos.gov.co/resource/jbjy-vk9h.json",
            )

        with mock.patch.object(core, "_http_get", fake_http_get):
            result = core.search_contracts(
                contract_id="CO1.PCCNTR.8720065",
                limit=1,
                view="compact",
            )
        self.assertEqual(len(calls), 1)
        call = calls[0]
        self.assertEqual(call["dataset_id"], "jbjy-vk9h")
        self.assertEqual(call["required_identifier"], "id_contrato")
        self.assertEqual(call["params"]["$limit"], "2")
        select = call["params"]["$select"]
        self.assertIn("id_contrato", select)
        self.assertNotIn("descripcion_del_proceso", select)
        self.assertNotIn("objeto_del_contrato", select)
        self.assertEqual(result["envelope"]["view"], "compact")

    def test_complementary_failure_is_partial_not_empty(self):
        router = _history_router(
            **{
                "u8cx-r425": core.SecopError(
                    "upstream boom", dataset_id="u8cx-r425", status=500
                )
            }
        )
        with mock.patch.object(
            core, "search_contracts", return_value=_base_result([_contract_row()])
        ), mock.patch.object(core, "_http_get", router):
            result = research.get_contract_history("CO1.PCCNTR.8720065", limit=5)
        self.assertTrue(result["ok"])
        self.assertTrue(result["envelope"]["partial"])
        self.assertEqual(
            result["sources"]["contract_modifications"]["status"], "error"
        )
        self.assertNotIn("items", result["sources"]["contract_modifications"])
        self.assertIsNone(result["sources"]["contract_modifications"]["count"])
        self.assertEqual(result["sources"]["contracts"]["status"], "present")
        self.assertTrue(result["errors"])
        self.assertTrue(
            any("partial history" in note for note in result["notes"])
        )

    def test_base_error_is_explicit_and_complementary_sources_still_reported(self):
        router = _history_router()
        with mock.patch.object(
            core,
            "search_contracts",
            side_effect=core.SecopError(
                "base boom", dataset_id="jbjy-vk9h", status=503
            ),
        ), mock.patch.object(core, "_http_get", router):
            result = research.get_contract_history("CO1.PCCNTR.8720065", limit=5)
        self.assertFalse(result["ok"])
        self.assertIn("error", result)
        self.assertEqual(result["sources"]["contracts"]["status"], "error")
        self.assertTrue(result["envelope"]["partial"])
        self.assertEqual(
            result["sources"]["contract_process"]["status"], "present"
        )
        self.assertTrue(
            any(err["source"] == "contracts" for err in result["errors"])
        )

    def test_base_empty_is_not_proof_of_nonexistence(self):
        router = _history_router(
            **{
                "p6dx-8zbt": [],
                "u8cx-r425": [],
                "cb9c-h8sn": [],
                "dmgg-8hin": [],
            }
        )
        with mock.patch.object(
            core, "search_contracts", return_value=_base_result([])
        ), mock.patch.object(core, "_http_get", router):
            result = research.get_contract_history("CO1.PCCNTR.8720065", limit=5)
        self.assertTrue(result["ok"])
        self.assertEqual(result["sources"]["contracts"]["status"], "empty")
        self.assertEqual(
            result["sources"]["attachments_2026"]["status"], "empty"
        )
        notes = " ".join(result["notes"])
        self.assertIn("not proof", notes)
        self.assertIn("No 2026 attachment-index rows", notes)

    def test_base_identity_mismatch_is_error_not_empty(self):
        with mock.patch.object(
            core,
            "search_contracts",
            return_value=_base_result(
                [_contract_row(id_contrato="CO1.PCCNTR.9999999")]
            ),
        ), mock.patch.object(core, "_http_get", _history_router()):
            result = research.get_contract_history("CO1.PCCNTR.8720065", limit=5)
        base = result["sources"]["contracts"]
        self.assertFalse(result["ok"])
        self.assertEqual(base["status"], "error")
        self.assertEqual(base["error"]["reason"], "identity_mismatch")
        self.assertNotIn("items", base)
        self.assertTrue(result["envelope"]["partial"])
        self.assertTrue(
            any(
                err.get("reason") == "identity_mismatch"
                for err in result["errors"]
            )
        )
        self.assertTrue(
            any("not reported as empty" in note for note in result["notes"])
        )

    def test_attachment_identity_mismatch_is_error_not_empty(self):
        router = _history_router(
            **{
                "dmgg-8hin": [
                    _attachment_row(n_mero_de_contrato="SDS-CS-345-2025")
                ]
            }
        )
        with mock.patch.object(
            core, "search_contracts", return_value=_base_result([_contract_row()])
        ), mock.patch.object(core, "_http_get", router):
            result = research.get_contract_history("CO1.PCCNTR.8720065", limit=5)
        attachments = result["sources"]["attachments_2026"]
        self.assertTrue(result["ok"])
        self.assertTrue(result["envelope"]["partial"])
        self.assertEqual(attachments["status"], "error")
        self.assertEqual(attachments["error"]["reason"], "identity_mismatch")
        self.assertNotIn("items", attachments)
        self.assertTrue(
            any(
                err["source"] == "attachments_2026"
                and err.get("reason") == "identity_mismatch"
                for err in result["errors"]
            )
        )
        self.assertTrue(
            any(
                "returned rows with a different contract identity" in note
                for note in result["notes"]
            )
        )

    def test_attachment_unsafe_download_url_is_removed_entirely(self):
        bad_urls = (
            "https://evil.example/x",
            "http://community.secop.gov.co/x",
            "https://user@community.secop.gov.co/x",
        )
        for bad in bad_urls:
            with self.subTest(bad=bad):
                router = _history_router(
                    **{
                        "dmgg-8hin": [
                            _attachment_row(
                                url_descarga_documento={"url": bad}
                            )
                        ]
                    }
                )
                with mock.patch.object(
                    core,
                    "search_contracts",
                    return_value=_base_result([_contract_row()]),
                ), mock.patch.object(core, "_http_get", router):
                    result = research.get_contract_history(
                        "CO1.PCCNTR.8720065", limit=5
                    )
                attachment = result["sources"]["attachments_2026"]["items"][0]
                self.assertNotIn("url_descarga_documento", attachment)
                self.assertNotIn(
                    bad, json.dumps(result, ensure_ascii=False)
                )
                self.assertEqual(
                    result["sources"]["attachments_2026"]["rejected_urls"], 1
                )

    def test_truncation_preserves_limit_rows_and_flag(self):
        router = _history_router(
            **{
                "u8cx-r425": [
                    _modification_row(identificador_modificacion=f"CO1.CTRMOD.{i}")
                    for i in range(3)
                ]
            }
        )
        with mock.patch.object(
            core, "search_contracts", return_value=_base_result([_contract_row()])
        ), mock.patch.object(core, "_http_get", router):
            result = research.get_contract_history("CO1.PCCNTR.8720065", limit=2)
        modifications = result["sources"]["contract_modifications"]
        self.assertEqual(modifications["count"], 2)
        self.assertTrue(modifications["truncated"])
        self.assertTrue(result["envelope"]["truncated"])
        self.assertTrue(
            any("truncated to 2" in note for note in result["notes"])
        )

    def test_invalid_contract_or_limit_is_rejected(self):
        for contract_id in (
            "",
            "CO1.BDOS.9163847",
            "CO1.REQ.9419856",
            "123456",
        ):
            with self.subTest(contract_id=contract_id):
                with self.assertRaises(ValueError):
                    research.get_contract_history(contract_id)
        for limit in (0, 31):
            with self.subTest(limit=limit):
                with self.assertRaises(ValueError):
                    research.get_contract_history("CO1.PCCNTR.8720065", limit=limit)


if __name__ == "__main__":
    unittest.main()
