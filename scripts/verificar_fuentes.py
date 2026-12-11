"""Sondeo manual de registros públicos. Excluido de las pruebas offline."""

import sys

from secop_colombia.core import SecopError, get_process, search_processes
from secop_colombia.research import get_contract_history, search_paa


def verify(label, result, field, expected):
    items = result.get("items")
    if not isinstance(items, list) or not any(
        isinstance(item, dict) and item.get(field) == expected for item in items
    ):
        raise RuntimeError(f"{label}: la fuente no devolvió el registro de control")
    print(f"{label}: registro presente ({expected})")


def verify_history(history, contract_id):
    sources = history.get("sources", {})
    for key, field in (
        ("contracts", "id_contrato"),
        ("contract_process", "id_contrato"),
        ("contract_modifications", "id_contrato"),
        ("contract_additions", "id_contrato"),
        ("attachments_2026", "n_mero_de_contrato"),
    ):
        source = sources.get(key, {})
        if source.get("status") != "present":
            raise RuntimeError(f"Historial / {key}: estado {source.get('status', 'no informado')}")
        verify(f"Historial / {key}", source, field, contract_id)


def verify_process_search_extensions():
    filters = {
        "nit": "890201222",
        "since": "2026-12-01",
        "until": "2026-12-02",
        "view": "compact",
        "limit": 5,
    }
    verify("SECOP II filtro de título",
           search_processes(text="exequial", text_scope="title", **filters),
           "id_del_proceso", "CO1.REQ.11412469")
    verify("SECOP II UNSPSC adicional",
           search_processes(unspsc="48131501", unspsc_scope="any", **filters),
           "id_del_proceso", "CO1.REQ.11412469")


def main():
    contract_id = "CO1.PCCNTR.8720065"
    try:
        verify("SECOP II procesos", get_process("CO1.NTC.11310885", limit=2),
               "id_del_proceso", "CO1.REQ.11412469")
        compact = search_processes(nit="890201222", municipality="Bucaramanga",
                                   unspsc="85171500", since="2026-12-01", until="2026-12-02",
                                   min_value="235000000", max_value="235000000",
                                   view="compact", limit=3)
        verify("SECOP II filtros + compacto", compact, "id_del_proceso", "CO1.REQ.11412469")
        verify_process_search_extensions()
        verify("SECOP II PAA", search_paa(text="exequiales", nit="890201222", year=2026,
                                        unspsc="85171500", limit=10),
               "procesos_relacionados", "SDS-SASI-007-2026")
        verify_history(get_contract_history(contract_id, limit=2), contract_id)
    except (SecopError, RuntimeError) as exc:
        print(f"Sondeo en vivo no confirmado: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
