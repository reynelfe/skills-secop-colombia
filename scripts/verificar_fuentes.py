"""Sondeo manual de dos registros públicos. Excluido de las pruebas offline."""

import json
import sys

from secop_colombia.core import SecopError, get_process, search_contracts


def verify(label, result, expected):
    items = result.get("items")
    if not isinstance(items, list) or not any(
        expected in json.dumps(item, ensure_ascii=False) for item in items
    ):
        raise RuntimeError(f"{label}: la fuente no devolvió el registro de control")
    print(f"{label}: registro presente ({expected})")


def main():
    try:
        verify("SECOP II procesos", get_process("CO1.NTC.11310885", limit=2),
               "CO1.REQ.11412469")
        verify("SECOP II contratos", search_contracts(contract_id="CO1.PCCNTR.8720065", limit=2),
               "CO1.PCCNTR.8720065")
    except (SecopError, RuntimeError) as exc:
        print(f"Sondeo en vivo no confirmado: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
