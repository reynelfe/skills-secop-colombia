# SECOP Colombia: caja de herramientas para investigar contratación pública

Esta carpeta reúne guías, plantillas y skills para **investigar** procesos y contratos públicos de Colombia en SECOP I y SECOP II, y para decidir con evidencia si tiene sentido **postular** a un proceso concreto.

No es un bot de licitaciones, no presenta ofertas, no evade CAPTCHA y no reemplaza la revisión jurídica ni la lectura del pliego oficial.

## Qué contiene

| Pieza | Para qué sirve |
|---|---|
| `docs/` | Guías cortas: fuentes, ciclo de vida, API Socrata, elegibilidad, evidencia, fallos y precios. |
| `templates/` | Fichas, matrices CSV y checklists listos para copiar. Sin datos personales. |
| `.opencode/skills/secop-investigacion/` | Skill para investigar un proceso, entidad, NIT, mercado o competencia. |
| `.opencode/skills/secop-postulacion/` | Skill para evaluar elegibilidad y preparar un go/no-go. |
| CLI `secop` | Atajo de lectura sobre las fuentes oficiales. Si no está instalado, usa la API. |
| MCP (opcional) | Expone las mismas consultas de lectura a un agente. Solo lectura. |

## Ruta de 15 minutos

1. Lee `docs/01-secop-i-vs-ii.md` para saber qué plataforma y qué dataset mirar.
2. Identifica el proceso: `CO1.REQ...`, `CO1.NTC...` o contrato `CO1.PCCNTR...`.
3. Consulta con CLI o API:
   ```bash
   secop sources
   secop search --nit 900000000 --limit 20
   secop contracts --nit 900000000 --limit 20
   secop process --help
   ```
   No inventes banderas: usa `--help` para ver las opciones reales.
4. Abre el proceso en el portal y verifica fase, cronograma, adendas y documentos.
5. Llena `templates/ficha-proceso.md` y registra cada dato en `templates/registro-evidencias.csv`.
6. Si el objetivo es postular, pasa a `docs/05-elegibilidad.md` y a la skill `secop-postulacion`.
7. Si aún no hay convocatoria, revisa el [radar del PAA](13-radar-e-historial.md). Si ya hay contrato, usa el historial por `CO1.PCCNTR` y conserva el estado de cada fuente.

## Reglas de la casa

- **Solo lectura.** Ninguna guía autoriza presentar ofertas, enviar mensajes, firmar, pagar ni modificar nada en SECOP.
- **Humano en el medio.** Login, CAPTCHA y actos de postulación los ejecuta una persona en el navegador.
- **Fuente oficial primero.** Portal SECOP y datasets de datos.gov.co; la prensa solo contextualiza.
- **Verificado vs. prescrito.** Una fecha del dataset no es una promesa: el cronograma vigente y las adendas mandan.
- **Sin datos privados.** No publiques datos de Novavida ni datos personales innecesarios. Los datasets traen correos, teléfonos y documentos: minimízalos.
- **Sin conclusiones automáticas.** Elegibilidad, adjudicación y precios se sustentan con documentos y revisión humana.

## Convenciones

- `CO1.REQ...`: identificador del proceso en SECOP II.
- `CO1.NTC...`: identificador de una publicación/fase (notice UID) en la URL pública.
- `CO1.PCCNTR...`: identificador de contrato.
- `CO1.BDOS...`: identificador de negocio/proceso usado en algunos datasets.
- Valores monetarios: pesos colombianos (COP) salvo que el documento diga otra moneda. Los datasets no siempre incluyen el campo moneda.
- Fechas: los datasets usan *floating timestamps* sin zona horaria. No asumas UTC; contrasta con el portal y la hora Colombia.
- “Dataset” = tabla publicada en datos.gov.co vía API Socrata.

## Estado de verificación

Datos y enlaces contrastados el **2026-12-10**. Los conteos y campos pueden cambiar; vuelve a consultar antes de citar. Los enlaces oficiales de `funcionpublica.gov.co` pueden fallar por cadena TLS en entornos automatizados: ábrelos en el navegador.

## Licencia y atribución

Los datasets de SECOP son publicados por la Agencia Nacional de Contratación Pública – Colombia Compra Eficiente (ANCP-CCE) en datos.gov.co bajo **CC BY-SA 4.0**. Al reutilizarlos, cita la fuente y conserva la licencia. La licencia de estas guías y plantillas la define el repositorio; no la asumas por este archivo.

## Siguiente lectura

- Fuentes y campos: `docs/03-fuentes-oficiales.md`
- Ciclo de vida y adendas: `docs/02-ciclo-de-vida.md`
- Consultas: `docs/04-api-socrata.md`
- Radar e historial: `docs/13-radar-e-historial.md`
- Límites y fallos: `docs/07-fallos-y-limites.md`
