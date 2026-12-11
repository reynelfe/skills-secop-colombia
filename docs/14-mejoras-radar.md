# Alternativas para fortalecer el radar SECOP

La prueba exequial de Novavida mostró dos problemas distintos: **recuperar las filas sin perder cobertura** y **decidir cuáles representan una compra comparable**. Un buscador más amplio no resuelve por sí solo la segunda parte.

## Comprobaciones puntuales

Consultas directas a Datos Abiertos del **2026-12-10, hora Colombia**:

| Dataset | Consulta | Resultado |
|---|---|---|
| [Detalle PAA](https://www.datos.gov.co/d/9sue-ezhx) | Una fila, `annio = 2026` | HTTP 200, una fila. No confirma disponibilidad sostenida ni cobertura sectorial. |
| Detalle PAA | `count(*)` con `annio = 2027`, sin filtro sectorial | HTTP 200, **5.891 filas de ítem/versión**, no 5.891 planes ni compras únicas. |
| Detalle PAA | `annio = 2027`, descripción contiene `exequial` o `funerari`, o categorías contienen `85171500` | HTTP 200, ninguna fila. No prueba ausencia de compras funerarias ni falta de publicación de la vigencia. |
| [Procesos](https://www.datos.gov.co/d/p6dx-8zbt) | Referencia exacta `SDS-SASI-007-2026` y `contains(lower(nombre_del_procedimiento), 'exequial')` | HTTP 200, `CO1.REQ.11412469`, título «SERVICIOS EXEQUIALES». Confirma la estrategia para ese caso, no su cobertura nacional. |

## Opciones y orden recomendado

| Prioridad | Alternativa | Qué mejora y qué no | Cómo validarla |
|---|---|---|---|
| 1 | **Barrido reanudable**: comenzar por la CLI, con perfiles de consulta, páginas guardadas y un resumen JSON. Dejar la exportación CSV como paso posterior. | Aísla una página fallida, evita repetir trabajo y deja trazabilidad. Con paginación por offset, reanudar no equivale a consultar una instantánea: la fuente puede cambiar durante la corrida. | Simular que falla la segunda página; comprobar que se conservan los éxitos y que reanudar no duplica identificadores ni declara completa la vía fallida. |
| 2 | **Filtro opcional de título**: conservar `$q` y agregar una búsqueda literal por subcadena en el título, junto con perfiles de sinónimos y códigos. | La vía de título reduce menciones incidentales y `exequial` encuentra `exequiales`. También pierde títulos genéricos, truncados o con otras variantes; por eso complementa y no sustituye las demás vías. | Comparar contra una muestra etiquetada: Bucaramanga debe aparecer; «ALBERGUES II» no debe entrar por título. Medir precisión y recuperación de esa muestra antes de cambiar valores por defecto. |
| 3 | **Diagnóstico por fuente**: una consulta mínima muestra si responde el endpoint y otra con los filtros muestra si hay coincidencias. Para trabajo recurrente, probar un corte oficial filtrado y guardado localmente. | Un CSV oficial es un formato alternativo de la misma fuente; puede funcionar si falla una consulta JSON, pero no independiza de una caída de Datos Abiertos. El PAA público de SECOP II o el plan publicado por la entidad aportan contraste por entidad, no un universo nacional equivalente. | Verificar época, filtros, columnas, versión y fecha de captura. Etiquetar el último corte válido como histórico; nunca devolverlo como dato en tiempo real sin advertencia. |
| 4 | **Señales explicables de revisión**: recepción aparentemente vencida, posibles republicaciones, valores no comparables y calidad incompleta. | Ayuda a priorizar el expediente, sin cambiar el estado publicado ni fusionar avisos automáticamente. Los agregados requieren una unidad, moneda y denominador explícitos. | Usar los casos de Policía, Girón y Valle del Cauca como ejemplos y confirmar que solo se marcan candidatos; ningún monto o fila se modifica. |
| 5 | **Contraste de competencia**: vista completa por ID, historial por contrato y revisión del acto; evaluar OCDS/EDCA como segunda representación de adjudicaciones. | La vista completa ya expone el proveedor reportado cuando existe. OCDS puede dar otra estructura para cruzar adjudicación y contrato, pero no se ha verificado su cobertura, latencia o equivalencia de IDs para los casos del informe. No hace falta agregar documentos de identidad. | Validar una muestra contra el expediente; si se evalúa OCDS, medir cobertura y concordancia por IDs oficiales, no por parecido de nombres. |
| 6 | **Índice local para investigaciones recurrentes**: importar cortes minimizados en SQLite y evaluar búsqueda por campos y normalización en español. | Permite búsquedas y agregaciones reproducibles sin repetir consultas masivas. Tiene coste de descarga, almacenamiento, actualización y control de privacidad; no reemplaza el cronograma oficial. | Comparar latencia y cobertura con el barrido directo y comprobar que cada resultado identifica el corte y su procedencia. Adoptarlo solo si justifica ese mantenimiento. |

**Primera entrega:** barrido reanudable desde CLI, filtro de título opcional y búsqueda optativa en categorías UNSPSC adicionales de procesos. Véase [cómo ejecutarlos](13-radar-e-historial.md#reanudar-un-barrido-desde-la-cli). El barrido escribe un estado JSON local; no se ejecuta desde MCP.

**Siguientes pasos:** mantener los totales de PAA y los indicadores de mercado fuera del radar automático hasta validar versiones, cobertura y comparabilidad. Si las consultas por offset se vuelven un cuello de botella, evaluar paginación por clave estable con el orden y el desempate de cada dataset. No migrar todo a SODA3 solo por paginación: primero comprobar soporte, credenciales y paridad en Datos Abiertos.

### Fuentes para evaluar las alternativas

- [Socrata: límite y paginación](https://dev.socrata.com/docs/queries/limit.html) y [SODA3: consultas y exportación](https://dev.socrata.com/docs/queries/index.html).
- [Colombia Compra Eficiente: consulta pública del PAA](https://operaciones.colombiacompra.gov.co/plan-anual-de-adquisiciones/que-es-el-plan-anual-de-adquisiciones).
- [Colombia Compra Eficiente: datos abiertos en OCDS/EDCA](https://operaciones.colombiacompra.gov.co/datos-abiertos/datos-abiertos-del-secop-en-el-estandar-ocdsedca).
