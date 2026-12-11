# SECOP Colombia · Kit de investigación

Herramientas no oficiales de **solo lectura** para encontrar procesos y contratos públicos en Colombia, revisar sus expedientes y decidir si vale la pena preparar una oferta. No requieren usuario de SECOP. No son asesoría jurídica ni sustituyen el expediente oficial.

| Componente | Para qué sirve |
|---|---|
| CLI `secop` | Buscar compras planeadas, procesos y contratos, consultar el historial de un contrato y reanudar barridos de varias consultas. Devuelve JSON. |
| API `secop-api` | Usar las mismas consultas desde scripts o aplicaciones locales, con descripción OpenAPI. |
| MCP `secop-mcp` | Dar a un asistente acceso a las consultas de solo lectura por `stdio`. |
| Skills, guías y plantillas | Verificar pliego y adendas, comparar antecedentes y documentar la decisión de ofertar. |

## Empezar

Python 3.11 o posterior. Desde esta carpeta, en Linux o macOS:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e .

.venv/bin/secop sources
.venv/bin/secop paa --text exequiales --nit 890201222 --year 2026 --unspsc 85171500
.venv/bin/secop search --municipality Bucaramanga --unspsc 85171500 --view compact --limit 5
.venv/bin/secop process SDS-SASI-007-2026 --nit 890201222
.venv/bin/secop process CO1.NTC.11310885
.venv/bin/secop contracts --contract-id CO1.PCCNTR.8720065
.venv/bin/secop history CO1.PCCNTR.8720065 --limit 5
.venv/bin/secop radar templates/radar-exequial.json --state radar-exequial.secop-state.json
```

El proceso de ejemplo se usa para aprendizaje, no como alerta de una convocatoria abierta. Su aviso de oferta `CO1.NTC.11348342` era visible en el portal pero no en la exportación consultada. El contrato `CO1.PCCNTR.8720065` corresponde a **otro proceso**, de 2025. Para relacionar un proceso y sus contratos usa `id_del_portafolio` (`CO1.BDOS…`) con `secop contracts --process-id`, y confirma el vínculo en el expediente. Consulta `secop <comando> --help` para ver filtros y paginación. En Windows, usa el ejecutable equivalente en `.venv\Scripts\`.

Las consultas llegan a **Datos Abiertos Colombia** (Socrata). No se necesita un token para empezar. Si la plataforma limita consultas, puedes exportar `SECOP_SOCRATA_APP_TOKEN` con tu token de aplicación Socrata; no lo pegues aquí ni en el repositorio. `sources` no necesita red.

## API local

```sh
.venv/bin/secop-api
# En otra terminal:
curl -fsS http://127.0.0.1:8765/health
curl -fsS http://127.0.0.1:8765/openapi.json
curl -fsS 'http://127.0.0.1:8765/process?reference=SDS-SASI-007-2026&nit=890201222'
```

Rutas GET: `/health`, `/sources`, `/processes`, `/process`, `/contracts`, `/paa`, `/contract-history` y `/openapi.json`. Es una API de escritorio sin autenticación: **no la publiques detrás de un proxy ni la expongas a Internet**.

## OpenCode y otros clientes MCP

```sh
.venv/bin/python -m pip install -e '.[mcp]'
opencode .
```

Abre este directorio como proyecto y comprueba `secop` en `/mcps` desde esa sesión. `opencode.jsonc` arranca el MCP local con el entorno `.venv` de este proyecto; no modifica tu configuración global. En otro cliente MCP, configura el ejecutable `secop-mcp` de ese entorno con transporte **stdio**. En Windows cambia `command` a `[".venv/Scripts/secop-mcp.exe"]`.

Skills incluidas: `secop-investigacion` para búsqueda y verificación del expediente, y `secop-postulacion` para evaluar requisitos y documentar una decisión. Consulta las [guías](docs/) y [plantillas](templates/).

Ejemplo de solicitud: «`@secop-investigacion` Busca servicios exequiales planeados y publicados en Santander. Separa el PAA de la convocatoria, usa la vista compacta y marca los cierres no verificados. Para los casos prioritarios usa `@secop-postulacion` y arma la matriz de requisitos sin dar por hecho que cumplimos».

## Qué confiar y qué comprobar

- El kit consulta fuentes de **SECOP II**: procesos, contratos, planeación y modificaciones. Consulta `secop sources` para distinguir las fuentes automatizadas de las referencias para revisión manual. No automatiza SECOP I, la Tienda Virtual ni la descarga de documentos.
- **El PAA no es una convocatoria.** La fecha prevista y el valor programado ayudan a anticiparse, no confirman recepción de ofertas ni presupuesto definitivo. El historial contractual no suma filas de modificaciones ni convierte resultados parciales en ausencia de cambios. Consulta la [guía del radar e historial](docs/13-radar-e-historial.md).
- Para ampliar la búsqueda manualmente, consulta [SECOP I desde 2018](https://datos.gov.co/d/f789-7hwg), [SECOP I histórico hasta 2017](https://datos.gov.co/d/qddk-cgux) y [SECOP Integrado](https://datos.gov.co/d/rpmr-utcd). Este último contiene procesos que finalizaron con contrato: sirve para antecedentes, no como inventario de convocatorias abiertas.
- **El día de consulta no es el día de actualización del expediente.** Un mismo número puede tener varios avisos o fases. Un resultado vacío, una fecha exportada o la palabra «Publicado» no prueban que se pueda ofertar.
- En [SECOP II](https://www.colombiacompra.gov.co/secop/secop-ii), revisa el aviso de la fase de oferta, el pliego definitivo, las adendas, la zona horaria y las restricciones. Si el portal pide validación humana, complétala manualmente. El kit no evade esa validación, no inicia sesión, no sube archivos y no presenta ni envía ofertas.
- Mantén por fuera del repositorio público las ofertas, estudios internos, los archivos de trabajo con datos personales y las credenciales.

## Verificación y publicación

```sh
.venv/bin/python -m unittest discover -s tests -v
```

Las pruebas automatizadas no necesitan consultar las fuentes oficiales. Antes de publicar cualquier cambio, revisa el diff y los archivos que irían a GitHub. Consulta [CONTRIBUTING](CONTRIBUTING.md) y el [historial de cambios](CHANGELOG.md). La licencia MIT cubre el código y la documentación originales, no cambia los términos de los datos o documentos de terceros.

Para comprobar manualmente los registros de control contra las API oficiales, ejecuta `.venv/bin/python scripts/verificar_fuentes.py`. Si la fuente cambia, se demora o no está disponible, ese sondeo puede fallar sin que fallen las pruebas locales.
