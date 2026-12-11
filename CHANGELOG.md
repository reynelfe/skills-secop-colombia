# Cambios

## Sin publicar

- Búsqueda opcional por título y por categorías UNSPSC adicionales en procesos; se conservan los filtros predeterminados.
- Barrido reanudable por vías independientes desde `secop radar`, con páginas persistidas localmente y un resumen de cobertura.
- Un reintento ante fallos transitorios de Socrata y metadatos de paginación PAA más precisos.

## 0.2.0

- Radar del Plan Anual de Adquisiciones de SECOP II, con filtros por vigencia, entidad y UNSPSC.
- Filtros estructurados y vista compacta en procesos y contratos. Se conserva la vista completa por defecto.
- Historial de contratos por `CO1.PCCNTR`, con estado por fuente, montos separados y metadatos de adjuntos del índice 2026.
- Acceso a las mejoras desde la CLI, la API local y el MCP.

## 0.1.0 — 2026-12-10

- Búsqueda de procesos y contratos de SECOP II en Datos Abiertos Colombia, con filtros, paginación y procedencia.
- CLI, API HTTP local descrita con OpenAPI, y servidor MCP opcional por `stdio`.
- Skills, guías y plantillas en español para contrastar expedientes y evaluar una postulación.
- Primera verificación contra las fuentes públicas. SECOP I e Integrado se enlazan como referencias para consulta manual; no se automatiza la plataforma transaccional.
