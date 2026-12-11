---
name: SECOP Investigación
description: Investiga procesos, entidades, contratos y competencia en SECOP I/II con fuentes oficiales, CLI/API/MCP y evidencia trazable. Usar para responder preguntas sobre contratación pública colombiana, precios, adendas, competencia o antecedentes de una entidad o NIT.
---

# SECOP Investigación

Skill de **solo lectura** para investigar contratación pública colombiana. Produce evidencia fechada y una ficha; no presenta ofertas ni toma decisiones legales.

## Cuándo usarla

- “¿Qué procesos tiene la entidad X / el NIT Y?”
- “¿Quién compite y a qué precios en este UNSPSC?”
- “¿Este proceso está abierto, adjudicado o cancelado?”
- “¿Qué antecedentes y adendas tiene?”
- “Necesito un informe con fuentes para decidir si postular.”

## Reglas duras

1. **Solo lectura.** No presentes ofertas, no envíes mensajes, no firmes, no pagues.
2. **Humano en el portal.** Login, CAPTCHA y WAF se resuelven en navegador; no los evadas.
3. **Fuente oficial.** Portal SECOP y datasets de datos.gov.co. La prensa solo contextualiza.
4. **Identidad antes que coincidencia.** Ancla en `CO1.REQ`, `CO1.NTC`, `CO1.PCCNTR` y `CO1.BDOS`; mismo NIT o mismo valor no prueban el mismo proceso/contrato.
5. **Confianza explícita.** Verificado / consistente / parcial / no verificado.
6. **Sin datos personales innecesarios.** No publiques cédulas, correos, teléfonos ni documentos de personas naturales. No uses datos privados de Novavida.
7. **Fechas:** distingue “observada en dataset” de “prescrita en cronograma/adenda”. No prometas fechas ni adjudicación.

## Rutas

- `references/...` es relativo a esta skill.
- `docs/...` y `templates/...` son relativos a la raíz del proyecto: desde esta skill, `../../../docs/...` y `../../../templates/...`.

## Flujo

1. **Delimita** la pregunta: entidad/NIT, proceso, UNSPSC, periodo, región y decisión que se busca.
2. **Inventario de fuentes.** `secop sources` lista el catálogo (offline; no prueba red). Usa PAA para planeación, SECOP II Procesos para convocatorias y Contratos/Modificaciones para ejecución contractual. No confundas planeación con plazo de oferta.
3. **Recupera** con filtros acotados:
   - `secop search --nit 900000000 --limit 20`
   - `secop search --text "servicio" --since 2025-01-01 --until 2025-12-31`
   - `secop search --text exequial --text-scope title --since 2026-01-01 --until 2026-12-31`
   - `secop search --municipality Bucaramanga --unspsc 85171500 --view compact`
   - `secop radar templates/radar-exequial.json --state radar-exequial.secop-state.json`
   - `secop paa --nit 890201222 --year 2026 --unspsc 85171500`
   - `secop process REFERENCIA --nit 900000000`
   - `secop contracts --nit 900000000 --limit 20`
   - `secop history CO1.PCCNTR.8720065 --limit 5`
   - Si el CLI no está: `docs/04-api-socrata.md`.
4. **Ancla identidad**:
   - proceso: `id_del_proceso` (`CO1.REQ`) + `urlproceso` (`CO1.NTC`);
   - contrato: `id_contrato` (`CO1.PCCNTR`);
   - negocio: `p6dx.id_del_portafolio` ↔ `jbjy.proceso_de_compra` (`CO1.BDOS`).
5. **Verifica en el portal** el expediente, cronograma, adendas y documentos. Si el acceso automatizado falla, registra el fallo y pide revisión humana.
6. **Cuantifica** competencia y precios con comparables; declara moneda, unidad y tamaño de muestra. En el historial separa fuente sin coincidencias de fuente que falló y no sumes los valores de versiones o modificaciones. Para radares amplios, aplica el flujo de `docs/13-radar-e-historial.md`: variantes de texto y códigos como vías independientes, paginación con cobertura explícita, resultados parciales preservados y revisión de posibles republicaciones.
7. **Registra evidencia** en `templates/registro-evidencias.csv` y llena `templates/ficha-proceso.md`.
8. **Entrega** un informe corto con hallazgos, límites y siguiente paso. Si el objetivo es postular, pasa a la skill `secop-postulacion`.

## Consultas que debes evitar

- `codigo_principal_de_categoria LIKE '72%'`: los códigos traen prefijo `V1.`; usa `LIKE 'V1.72%'`.
- Filtrar `urlproceso` con `LIKE`: es tipo URL y falla. Obtén la columna y compara en cliente.
- Unir `p6dx` y `jbjy` por `id_contrato` sin verificar: no hay llave foránea estable.
- Sumar `precio_base` + `valor_total_adjudicacion` + `valor_del_contrato`.
- Tomar `cb9c-h8sn` como monto de adición: solo identifica eventos; usa `u8cx-r425` y el documento firmado.
- Contar filas como procesos: hay duplicados y varias fases/lotes.

## Entregables

- `templates/ficha-proceso.md`
- `templates/registro-evidencias.csv`
- `templates/informe-investigacion.md`
- `templates/matriz-precios.csv`
- `templates/matriz-competencia.csv`

## Referencias

- `references/fuentes.md`: datasets, campos, prefijos y trampas.
- `references/evidencia.md`: anclajes, confianza y citas.
- `docs/13-radar-e-historial.md`: radar PAA, consulta compacta y lectura del historial por ID.
- `docs/01-secop-i-vs-ii.md`, `docs/02-ciclo-de-vida.md`, `docs/03-fuentes-oficiales.md`, `docs/04-api-socrata.md`, `docs/06-triangulacion-evidencia.md`, `docs/07-fallos-y-limites.md`, `docs/09-analisis-de-precios.md`.

## Interoperabilidad

Produce la ficha y la evidencia que consume `secop-postulacion`. Usa los mismos IDs, nombres de archivo y niveles de confianza. Si no hay ficha, créala antes de evaluar elegibilidad.
