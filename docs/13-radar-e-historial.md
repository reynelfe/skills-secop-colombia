# Radar de compras e historial contractual

## 1. Anticipar sin confundir planeación con convocatoria

El [detalle del Plan Anual de Adquisiciones de SECOP II](https://www.datos.gov.co/d/9sue-ezhx) permite encontrar líneas previstas antes de que la entidad publique el proceso. Filtra por vigencia, texto, entidad o código UNSPSC; si conoces el NIT de la entidad, úsalo para evitar homónimos.

```sh
secop paa --nit 890201222 --year 2026 --text exequiales --unspsc 85171500 --limit 10
```

Es un ejemplo de investigación, no una alerta de una convocatoria vigente. Una línea del PAA puede cambiar de valor, versión, cronograma o identificador. Conserva el identificador del ítem, la versión y la fecha de la fuente. No sumes versiones diferentes como si fueran compras adicionales. Si el PAA enumera un proceso relacionado, búscalo por referencia y confirma el vínculo en SECOP II.

**Qué reportar:** entidad, objeto, vigencia y versión del plan, mes esperado, valor estimado y si hay un proceso relacionado. Marca como `planeado` lo que solo consta en el PAA. Solo el aviso correspondiente, el cronograma oficial y las adendas permiten confirmar una recepción de ofertas.

Lee `has_more` antes de interpretar `scan_exhausted`: el primero indica que se encontró al menos otra coincidencia; sigue `next_offset` sin cambiar los filtros. `scan_exhausted` describe el fin de las filas fuente de esa consulta, no que ya hayas recibido todas las coincidencias. En búsquedas UNSPSC, ambos pueden ser verdaderos si el último bloque de la fuente contiene más coincidencias de las que caben en la página. Si `scan_truncated=true`, el tope de exploración impidió confirmar el final: acota por entidad, año o texto.

## Búsquedas de cobertura amplia

1. **Consulta por vías separadas.** `text` en procesos usa `$q`: busca en varios campos y no garantiza variantes morfológicas. Para el caso exequial, combina búsquedas independientes por `exequial`, `exequiales`, `funeraria` y UNSPSC `85171500`. Añade códigos o palabras para segmentos concretos (pólizas, cofres) si están dentro del alcance. Pasar texto y código juntos restringe la consulta; no es una unión. En PAA, `text` busca una subcadena en la descripción.
2. **Separa cobertura de pertinencia.** Filtra o clasifica el título publicado, conservando por separado los casos de título genérico o incompleto para revisión. Una mención incidental en una descripción no hace comparable el objeto. Distingue servicio, plan, póliza y suministro. No rellenes títulos cortados ni localidades «No Definido» con inferencias.
3. **Pagina por vigencia, guarda cada éxito y registra cada fallo.** `count` cuenta la página, no el universo. En Code Mode, aísla vías independientes con `Promise.allSettled` y registra los errores dentro de cada paginador para conservar las páginas previas. Devuelve un resumen por vía con filtros, offsets, filas, estado (`completa`, `parcial`, `fallida`) y última página confirmada. No vuelques payloads completos al chat ni repitas el resultado con `console.log`. Si alcanzas un tope o falla una página, no publiques el resultado como censo.
4. **Distingue vacío de fuente no disponible.** Cero filas con escaneo concluido solo describe esa consulta, no prueba que la vigencia no se publicó. Si el PAA sigue fallando, prueba una consulta acotada directamente en [Datos Abiertos](https://www.datos.gov.co/d/9sue-ezhx) y registra el resultado, la fuente y la fecha. Una falla sin resolver deja parciales los totales y el calendario mensual; no los sustituyas por ceros.
5. **Cuenta avisos, no necesidades inferidas.** Une las vías y usa los identificadores oficiales para la unidad de conteo elegida. Distintos `CO1.BDOS` pueden corresponder a una republicación: marca candidatos para revisar en el expediente; no los fusiones por monto o título similar. Compara base y adjudicación en parejas de la misma unidad comparable, con valores positivos y alcance y moneda explícitos; separa anomalías como adjudicación superior a la base y nunca sumes los dos importes.
6. **Valida la evidencia antes de entregarla.** Escribe el registro con un generador CSV (por ejemplo, `csv.writer` en Python), vuelve a leerlo con un parser y verifica que cada fila tenga las mismas 11 columnas que el encabezado de `templates/registro-evidencias.csv`.

Consulta las [alternativas y pruebas puntuales del caso Novavida](14-mejoras-radar.md) para elegir mejoras de búsqueda, cobertura y recuperación ante fallos.

### Reanudar un barrido desde la CLI

```sh
secop radar templates/radar-exequial.json --state radar-exequial.secop-state.json --max-pages 12
```

El [perfil editable](../templates/radar-exequial.json) declara hasta 20 vías independientes. Cada vía tiene `id` único, `source` (`processes`, `contracts` o `paa`) y `filters` con los nombres de parámetros en guion bajo; `page_size` es opcional (1–100, por defecto 100). No pongas `limit`, `offset` ni `view` en `filters`: el radar gestiona la paginación y usa las vistas compactas donde están disponibles.

La CLI devuelve un resumen JSON y guarda las páginas en el estado local. Si una vía falla, las demás pueden seguir. Repite el mismo comando para retomar desde el último offset guardado; si cambias el perfil o quieres un corte nuevo, elige otro archivo de estado. Usa una sola ejecución por archivo. `complete` indica que esa vía llegó al final observado, `partial` que quedó incompleta y `failed` que falló sin páginas exitosas. La CLI sale con código `1` si no terminaron todas; revisa el motivo antes de publicar cifras.

`--max-pages` fija cuántas páginas nuevas intenta cada vía por ejecución (1–50, por defecto 12, y hasta 100 intentos en total por ejecución). Si la búsqueda PAA por UNSPSC alcanza el límite interno de exploración, reanudar con más páginas no amplía esa ventana: crea un perfil más acotado y usa un estado nuevo.

El archivo de estado contiene datos públicos y filtros de investigación: guárdalo localmente y evita subirlo por error al repositorio. El resumen distingue filas e identificadores únicos por fuente; no suma importes ni fusiona republicaciones. La paginación por offset no congela el dataset: si la fuente cambia entre llamadas o reanudaciones, pueden desplazarse filas.

### Combinar título y categorías UNSPSC

```sh
secop search --text exequial --text-scope title \
  --since 2026-01-01 --until 2026-12-31 --view compact
secop search --unspsc 48131501 --unspsc-scope any \
  --since 2026-01-01 --until 2026-12-31 --view compact
```

`title` busca una subcadena en el título publicado, sin distinguir mayúsculas. Trata `%` y `_` como espacios; no elimina tildes ni recupera información que no esté en ese título. `any` permite que el código UNSPSC exacto aparezca en la categoría principal o en las adicionales de **procesos**, en el formato de lista publicado (`V148131501` o `V1.48131501`, con coma y espacio entre códigos). No incluye códigos ausentes o escritos en otro formato. Para ampliar cobertura, ejecuta título y código en vías separadas; cuando pones ambos en una sola consulta, deben coincidir los dos.

## 2. Priorizar procesos con la vista compacta

```sh
secop search --municipality Bucaramanga --unspsc 85171500 \
  --min-value 100000000 --max-value 500000000 --view compact --limit 10
```

- `compact` reduce las columnas de salida y conserva los identificadores para pasar a `secop process REFERENCIA`. `full` sigue siendo el valor por defecto.
- El filtro de UNSPSC de procesos y contratos consulta el **código principal**; no descarta que un proceso no encontrado tenga ese código como categoría adicional.
- Los rangos se escriben sin separadores de miles; por ejemplo, `235000000`. En procesos filtran el presupuesto base y en contratos el valor contractual reportado. Solo usa una cifra para comparar precios si has verificado su moneda, unidad y alcance.
- El estado filtrado es el texto que publica el dataset. No significa «abierto ahora». `has_more` y `next_offset` describen la página, no la cantidad total de resultados.
- Si un «Abierto» tiene la recepción vencida según el dataset, márcalo para contraste; no lo declares abierto ni cerrado sin el cronograma y las adendas del expediente.
- Para la descripción contractual y `proveedor_adjudicado`, pide `view=full` por `CO1.PCCNTR` o `CO1.BDOS`. La vista compacta los omite; ambas vistas omiten documentos del proveedor. Verifica el adjudicatario en el acto oficial o en el expediente y evita difundir datos personales innecesarios.

## 3. Reconstruir el historial de un contrato

```sh
secop history CO1.PCCNTR.8720065 --limit 10
```

Usa el ID exacto del contrato, no un ID `CO1.REQ`, `CO1.NTC` o `CO1.BDOS`. El historial vincula registros publicados para ese ID e informa qué fuentes respondieron, cuáles no devolvieron coincidencias y cuáles fallaron. Una respuesta parcial **no** es prueba de que no haya modificaciones.
Como consulta varias fuentes, puede tardar más que una búsqueda normal. El límite aplica por fuente y una sección truncada no representa el historial completo.
Que un contrato figure como «Modificado» no demuestra una adición de monto o plazo.

- El [valor contractual](https://www.datos.gov.co/d/jbjy-vk9h), los [registros de modificaciones](https://www.datos.gov.co/d/u8cx-r425) y los [eventos de adición](https://www.datos.gov.co/d/cb9c-h8sn) cumplen funciones distintas. Una fila de modificaciones puede mostrar el valor registrado en esa versión, no el incremento. No la sumes automáticamente al contrato.
- El presupuesto inicial y el valor adjudicado proceden del **proceso** vinculado por el campo exacto `id_contrato`, si el dataset publica ese vínculo. No se reconstruyen restando modificaciones del valor contractual.
- El [índice de archivos de 2026](https://www.datos.gov.co/d/dmgg-8hin) aporta metadatos y enlaces HTTPS para las coincidencias exactas por ID contractual. No cubre todos los años ni todos los archivos; un índice vacío no demuestra ausencia de anexos.
- Comprueba los importes, el alcance de los cambios y las fechas efectivas en los documentos firmados. No se descargan archivos automáticamente.
