# Radar de compras e historial contractual

## 1. Anticipar sin confundir planeación con convocatoria

El [detalle del Plan Anual de Adquisiciones de SECOP II](https://www.datos.gov.co/d/9sue-ezhx) permite encontrar líneas previstas antes de que la entidad publique el proceso. Filtra por vigencia, texto, entidad o código UNSPSC; si conoces el NIT de la entidad, úsalo para evitar homónimos.

```sh
secop paa --nit 890201222 --year 2026 --text exequiales --unspsc 85171500 --limit 10
```

Es un ejemplo de investigación, no una alerta de una convocatoria vigente. Una línea del PAA puede cambiar de valor, versión, cronograma o identificador. Conserva el identificador del ítem, la versión y la fecha de la fuente. No sumes versiones diferentes como si fueran compras adicionales. Si el PAA enumera un proceso relacionado, búscalo por referencia y confirma el vínculo en SECOP II.

**Qué reportar:** entidad, objeto, vigencia y versión del plan, mes esperado, valor estimado y si hay un proceso relacionado. Marca como `planeado` lo que solo consta en el PAA. Solo el aviso correspondiente, el cronograma oficial y las adendas permiten confirmar una recepción de ofertas.

Si una búsqueda por UNSPSC alcanza el límite de exploración, acota por entidad, año o texto. Una página incompleta por ese límite no es lo mismo que agotar las coincidencias.

## 2. Priorizar procesos con la vista compacta

```sh
secop search --municipality Bucaramanga --unspsc 85171500 \
  --min-value 100000000 --max-value 500000000 --view compact --limit 10
```

- `compact` reduce las columnas de salida y conserva los identificadores para pasar a `secop process REFERENCIA`. `full` sigue siendo el valor por defecto.
- El filtro de UNSPSC de procesos y contratos consulta el **código principal**; no descarta que un proceso no encontrado tenga ese código como categoría adicional.
- Los rangos se escriben sin separadores de miles; por ejemplo, `235000000`. En procesos filtran el presupuesto base y en contratos el valor contractual reportado. Solo usa una cifra para comparar precios si has verificado su moneda, unidad y alcance.
- El estado filtrado es el texto que publica el dataset. No significa «abierto ahora». `has_more` y `next_offset` describen la página, no la cantidad total de resultados.

## 3. Reconstruir el historial de un contrato

```sh
secop history CO1.PCCNTR.8720065 --limit 10
```

Usa el ID exacto del contrato, no un ID `CO1.REQ`, `CO1.NTC` o `CO1.BDOS`. El historial vincula registros publicados para ese ID e informa qué fuentes respondieron, cuáles no devolvieron coincidencias y cuáles fallaron. Una respuesta parcial **no** es prueba de que no haya modificaciones.
Como consulta varias fuentes, puede tardar más que una búsqueda normal. El límite aplica por fuente y una sección truncada no representa el historial completo.

- El [valor contractual](https://www.datos.gov.co/d/jbjy-vk9h), los [registros de modificaciones](https://www.datos.gov.co/d/u8cx-r425) y los [eventos de adición](https://www.datos.gov.co/d/cb9c-h8sn) cumplen funciones distintas. Una fila de modificaciones puede mostrar el valor registrado en esa versión, no el incremento. No la sumes automáticamente al contrato.
- El presupuesto inicial y el valor adjudicado proceden del **proceso** vinculado por el campo exacto `id_contrato`, si el dataset publica ese vínculo. No se reconstruyen restando modificaciones del valor contractual.
- El [índice de archivos de 2026](https://www.datos.gov.co/d/dmgg-8hin) aporta metadatos y enlaces HTTPS para las coincidencias exactas por ID contractual. No cubre todos los años ni todos los archivos; un índice vacío no demuestra ausencia de anexos.
- Comprueba los importes, el alcance de los cambios y las fechas efectivas en los documentos firmados. No se descargan archivos automáticamente.
