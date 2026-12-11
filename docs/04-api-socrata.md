# API Socrata: consultas reproducibles

## Base

- Endpoint de filas: `https://www.datos.gov.co/resource/<ID>.json`
- Metadatos/esquema: `https://www.datos.gov.co/api/views/<ID>.json`
- Lectura pública sin autenticación.
- Token de aplicación opcional: header `X-App-Token`. Sin token hay límites de *throttling* más bajos.
- Documentación: <https://dev.socrata.com/docs/queries/> y <https://dev.socrata.com/docs/app-tokens.html>

## Parámetros SoQL útiles

| Parámetro | Función | Ejemplo |
|---|---|---|
| `$select` | Columnas o agregados | `$select=id_del_proceso,precio_base` |
| `$where` | Filtro | `$where=nit_entidad='900000000'` |
| `$order` | Orden | `$order=fecha_de_ultima_publicaci DESC` |
| `$limit` | Tamaño de página | `$limit=100` |
| `$offset` | Desplazamiento | `$offset=200` |
| `$group` | Agrupar | `$group=modalidad_de_contratacion` |
| `$having` | Filtrar grupos | `$having=count(*)>10` |

En `bash`, escapa `$` para que no lo expanda el shell:

```bash
curl -sG 'https://www.datos.gov.co/resource/p6dx-8zbt.json' \
  --data-urlencode '$select=id_del_proceso,referencia_del_proceso,estado_del_procedimiento,precio_base' \
  --data-urlencode "\$where=nit_entidad='900000000'" \
  --data-urlencode '$order=fecha_de_ultima_publicaci DESC' \
  --data-urlencode '$limit=20'
```

## Recetas

### 1. Verificar que el dataset está vivo

```bash
curl -s https://www.datos.gov.co/api/views/p6dx-8zbt.json \
  | jq '{name, rowsUpdatedAt, columnas: (.columns|length)}'
```

`rowsUpdatedAt` viene en epoch (segundos). Compáralo con la fecha de tu análisis.

### 2. Contar filas

```bash
curl -sG 'https://www.datos.gov.co/resource/p6dx-8zbt.json' \
  --data-urlencode '$select=count(*)'
```

No descargues el dataset completo: `p6dx-8zbt` supera los 9 millones de filas y cada dataset SECOP I supera los 6 millones. Filtra siempre.

### 3. Procesos de una entidad por NIT

```bash
curl -sG 'https://www.datos.gov.co/resource/p6dx-8zbt.json' \
  --data-urlencode '$select=id_del_proceso,referencia_del_proceso,nombre_del_procedimiento,fase,estado_del_procedimiento,precio_base,fecha_de_recepcion_de,adjudicado,valor_total_adjudicacion,urlproceso' \
  --data-urlencode "\$where=nit_entidad='900000000'" \
  --data-urlencode '$order=fecha_de_ultima_publicaci DESC' \
  --data-urlencode '$limit=50'
```

`nit_entidad` es **texto** en `p6dx-8zbt`: usa comillas simples y conserva ceros.

### 4. Un proceso concreto

```bash
curl -sG 'https://www.datos.gov.co/resource/p6dx-8zbt.json' \
  --data-urlencode '$select=*' \
  --data-urlencode "\$where=id_del_proceso='CO1.REQ.0000000'"
```

### 5. Contratos de una entidad

```bash
curl -sG 'https://www.datos.gov.co/resource/jbjy-vk9h.json' \
  --data-urlencode '$select=id_contrato,referencia_del_contrato,proceso_de_compra,estado_contrato,tipo_de_contrato,modalidad_de_contratacion,valor_del_contrato,fecha_de_firma,fecha_de_fin_del_contrato,es_pyme,urlproceso' \
  --data-urlencode '$where=nit_entidad=900000000' \
  --data-urlencode '$order=fecha_de_firma DESC' \
  --data-urlencode '$limit=50'
```

En `jbjy-vk9h`, `nit_entidad` es **número**: sin comillas. Si el NIT trae ceros a la izquierda, normaliza y prueba ambas variantes.

### 6. Competencia de un proceso

`hgi6-6wh3` lista proponentes por proceso, pero **no** trae `CO1.REQ`; usa `id_procedimiento`, `nit_entidad` y `fecha_publicaci_n`, y verifica contra el portal. Por defecto, agrega y no extraigas identidades de personas naturales.

```bash
curl -sG 'https://www.datos.gov.co/resource/hgi6-6wh3.json' \
  --data-urlencode '$select=id_procedimiento,count(*)' \
  --data-urlencode '$where=nit_entidad=900000000 AND fecha_publicaci_n >= "2026-01-01T00:00:00"' \
  --data-urlencode '$group=id_procedimiento' \
  --data-urlencode '$limit=100'
```

Si necesitas contar oferentes únicos, hazlo en local sobre una muestra autorizada y no publiques NIT, nombres ni documentos de personas naturales. El conteo de filas no equivale a número de ofertas.

### 7. Estadísticas descriptivas de valores adjudicados

```bash
curl -sG 'https://www.datos.gov.co/resource/p6dx-8zbt.json' \
  --data-urlencode '$select=count(*),avg(valor_total_adjudicacion),min(valor_total_adjudicacion),max(valor_total_adjudicacion)' \
  --data-urlencode "\$where=codigo_principal_de_categoria like 'V1.72%' AND adjudicado='Si'"
```

SoQL no calcula mediana ni cuartiles. Exporta una muestra filtrada y calcula en tu herramienta (Python, R, hoja de cálculo).

### 8. Conteo por modalidad o estado

```bash
curl -sG 'https://www.datos.gov.co/resource/p6dx-8zbt.json' \
  --data-urlencode '$select=modalidad_de_contratacion,count(*)' \
  --data-urlencode '$group=modalidad_de_contratacion' \
  --data-urlencode '$limit=50'
```

## Paginación

```bash
limit=1000
max_pages=20
offset=0
: > pagina.jsonl
for page in $(seq 1 "$max_pages"); do
  # 900000000 es un NIT ficticio; sustituye por uno con datos para ver resultados
  resp=$(curl -sS --fail --max-time 15 -G 'https://www.datos.gov.co/resource/p6dx-8zbt.json' \
    --data-urlencode '$select=id_del_proceso,urlproceso' \
    --data-urlencode "\$where=nit_entidad='900000000'" \
    --data-urlencode '$order=:id' \
    --data-urlencode "\$limit=$limit" \
    --data-urlencode "\$offset=$offset") || { echo "fallo HTTP o timeout; se detiene" >&2; break; }
  n=$(printf '%s' "$resp" | jq -er 'if type == "array" then length else error("not an array") end') \
    || { echo "respuesta no es un array JSON; se detiene" >&2; break; }
  [ "$n" -eq 0 ] && break
  if ! printf '%s' "$resp" | jq -c '.[]' >> pagina.jsonl; then
    echo "fallo al escribir JSONL; se detiene" >&2
    break
  fi
  [ "$n" -lt "$limit" ] && break
  offset=$((offset+limit))
done
```

La paginación es acotada: máximo de páginas, `--max-time 15`, orden estable por `:id` (identificador único de fila), validación de que la respuesta sea un array JSON y parada por página vacía o incompleta. Cada página se escribe como **JSON Lines** con `jq -c '.[]'` (un registro por línea), no como un array multilínea. Requiere `jq`. Ajusta `max_pages` a tu presupuesto; no la dejes como bucle infinito. No publiques los datos personales que pueda contener `urlproceso` o los documentos.

## Tipos y trampas

- **Números como texto**: Socrata puede devolver valores numéricos entre comillas. Convierte antes de sumar.
- **UNSPSC con prefijo**: los códigos vienen como `V1.72101500`, no como `72101500`. `LIKE '72%'` devuelve 0; usa `LIKE 'V1.72%'` o normaliza en cliente.
- **Identidad de negocio**: `p6dx.id_del_portafolio` y `jbjy.proceso_de_compra` son `CO1.BDOS...`; `CO1.REQ` es el proceso y `CO1.PCCNTR` el contrato. No los mezcles.
- **Fechas flotantes**: `2026-12-10T17:29:03.000`, sin zona horaria. No asumas UTC.
- **URL como objeto**: `urlproceso` llega como `{ "url": "..." }` y es de tipo `url`. `LIKE` sobre ese campo falla con `query.soql.type-mismatch`; obtén la columna y compara en cliente.
- **NIT**: texto en `p6dx`, número en `jbjy`. Normaliza a dígitos; no concatenes ni elimines el dígito de verificación sin criterio.
- **Duplicados**: hay filas idénticas para un mismo `id_del_proceso`. Deduplica solo filas exactamente iguales (`id_del_proceso` + `urlproceso` + `fase` + valores); conserva fases, lotes y métricas distintas, y reporta el criterio.
- **Sin llave foránea estable**: no asumas que `id_contrato` de `p6dx` une con `jbjy`. Cruza por NIT, referencia, fechas y URL, y verifica en el portal.
- **Límites**: si recibes `429`, espera y usa token. Si recibes `400`, revisa tipos y comillas.
- **Portal ≠ API**: la API no requiere CAPTCHA; el portal puede bloquear clientes automatizados con WAF. Ver `docs/07-fallos-y-limites.md`.

## Token

```bash
export SOCRATA_APP_TOKEN='...'
curl -sG -H "X-App-Token: $SOCRATA_APP_TOKEN" \
  'https://www.datos.gov.co/resource/p6dx-8zbt.json' \
  --data-urlencode '$limit=1'
```

Nunca guardes el token en el repositorio ni en las plantillas. Un token no es una credencial de SECOP: no da acceso a procesos privados ni a acciones de postulación.
