# Análisis de precios y competencia

## Qué valor es cuál

| Campo | Qué significa | Qué no significa |
|---|---|---|
| `precio_base` (`p6dx`) | Presupuesto/base proyectado del proceso | No es el valor adjudicado ni el precio de mercado |
| `valor_total_adjudicacion` (`p6dx`) | Valor reportado de la adjudicación | Puede ser 0/nulo o no incluir adiciones |
| `valor_del_contrato` (`jbjy`) | Valor del contrato | Confirma si incluye adiciones |
| `valor_modificacion` (`u8cx`) | Valor de una modificación | No siempre es una adición |
| `valor_de_pago_adelantado`, `valor_pagado` | Ejecución financiera | No es el precio de la oferta |

Nunca sumes estos campos entre sí sin entender qué representa cada uno. Antes de calcular, exige **moneda y unidad verificables** (COP, USD, SMMLV, valor total o unitario) en el documento o en el campo correspondiente. Los datasets de SECOP II no siempre incluyen un campo de moneda: no asumas COP por defecto.

`cb9c-h8sn` (adiciones) solo identifica eventos: `identificador`, `id_contrato`, `tipo`, `descripcion`, `fecharegistro`. **No trae monto ni días estructurados.** Para valores y periodos usa `u8cx-r425` (`valor_modificacion`, `dias_extendidos`, `proposito_modificacion`) y, sobre todo, el documento de modificación firmado. Verifica si `valor_del_contrato` ya incluye la modificación antes de sumarla: evita doble conteo.

## Método de comparación

1. **Define el comparable**: mismo UNSPSC (o familia), mismo tipo de contrato, misma región, ventana temporal y alcance similar.
2. **Limpia**: elimina nulos, 0, “No Definido” y filas exactamente duplicadas. **No dedupliques por `id_del_proceso` a ciegas**: conserva fases, lotes y métricas de valor distintas; deduplica solo registros idénticos y reporta el criterio.
3. **Normaliza**:
   - moneda verificada (no asumas COP; si conviertes, documenta tasa y fecha);
   - unidad (valor total, valor por lote, valor por unidad);
   - plazo (valor por mes o por unidad, si hay cantidades);
   - SMMLV del año, para comparar umbrales;
   - inflación/índice si comparas años distintos (documenta la fuente).
4. **Calcula**: n, mínimo, mediana, cuartiles, máximo y dispersión. SoQL no da mediana: exporta y calcula.
5. **Ajusta**: alcance, garantías, lugar, plazo, riesgos, adiciones.
6. **Reporta**: rango, no un número único; explica los supuestos.

## Ejemplo de matriz

| Proceso | UNSPSC | Entidad | Depto | Fecha | Base | Adjudicado | Contrato | Modificación reportada | Total verificado en documento | Fuente |
|---|---|---|---|---|---:|---:|---:|---:|---:|---|
| CO1.REQ.0000001 | V1.72102100 | ENTIDAD EJEMPLO | Bogotá | 2026-01-15 | 100.000.000 | 95.000.000 | 95.000.000 | — | Pendiente | p6dx/jbjy |
| CO1.REQ.0000002 | V1.72102100 | ENTIDAD EJEMPLO 2 | Bogotá | 2025-11-02 | 120.000.000 | 118.000.000 | 118.000.000 | 5.000.000 | Pendiente | p6dx/jbjy/u8cx |

Los valores son ficticios. No los uses como referencia de mercado. “Modificación reportada” no equivale a “adición”: confirma el concepto y si el valor contractual ya la incluye. El total verificado requiere evidencia documental independiente; no se calcula sumando esas columnas.

## Indicadores útiles

- **Relación adjudicado/base**: `valor_total_adjudicacion / precio_base`. Un valor muy cercano a 1 puede indicar poca competencia o base bien calibrada; no prueba nada por sí solo.
- **Número de ofertas**: `conteo_de_respuestas_a_ofertas` o `hgi6`. Puede estar subreportado.
- **Concentración**: porcentaje del valor adjudicado a un proveedor o a un grupo de NIT en un periodo.
- **Adiciones/modificaciones**: identifica eventos en `cb9c`; toma valores y días de `u8cx` y del documento firmado; verifica si ya están incluidos en `valor_del_contrato`.
- **Precio por unidad**: solo si el documento trae cantidades; los datasets no las traen.
- **Dispersión**: rango intercuartílico; con pocos datos, no saques conclusiones fuertes.

## Cómo construir el comparable con API

```bash
curl -sG 'https://www.datos.gov.co/resource/p6dx-8zbt.json' \
  --data-urlencode '$select=id_del_proceso,id_del_portafolio,referencia_del_proceso,nit_entidad,fase,numero_de_lotes,entidad,departamento_entidad,fecha_adjudicacion,precio_base,valor_total_adjudicacion,conteo_de_respuestas_a_ofertas,urlproceso' \
  --data-urlencode "\$where=codigo_principal_de_categoria like 'V1.72%' AND adjudicado='Si' AND fecha_adjudicacion >= '2025-01-01T00:00:00'" \
  --data-urlencode '$limit=1000'
```

Luego:

1. Conserva `id_del_proceso`, `id_del_portafolio`, fase, `numero_de_lotes` y valor; deduplica solo filas idénticas y documenta el criterio. `numero_de_lotes` es un conteo: el detalle de cada lote sale del pliego/documentos, no del dataset.
2. Cruza con `jbjy-vk9h` por `CO1.BDOS` (`id_del_portafolio` ↔ `proceso_de_compra`), referencia, fechas y URL; no por `id_contrato` sin verificar.
3. Identifica eventos de adición en `cb9c-h8sn`; toma montos/días de `u8cx-r425` y del documento firmado.
4. Verifica si `valor_del_contrato` ya incluye las modificaciones antes de sumar.
5. Calcula en tu herramienta.

## Señales de alerta

- Precio adjudicado muy por encima o por debajo del comparable, sin justificación de alcance.
- Base y adjudicación idénticas en muchos procesos del mismo comprador.
- Un solo oferente de forma recurrente.
- Adiciones que elevan el valor muy por encima del contrato inicial.
- Requisitos que reducen la competencia (experiencia muy específica, plazos cortos).
- Cambios de alcance después de la adjudicación sin adición documentada.

Estas señales son indicios para investigar, no pruebas de irregularidad. Reporta el hecho, la fuente y la fecha.

## Plantilla

- `templates/matriz-precios.csv`
- `templates/matriz-competencia.csv`
- `templates/informe-investigacion.md`
