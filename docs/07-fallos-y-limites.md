# Fallos, límites y qué hacer

## Límites duros

- **No hay automatización de postulación.** Presentar oferta, subsanar, enviar mensajes, firmar o pagar son actos humanos en el portal.
- **No se evade CAPTCHA ni WAF.** Si el portal bloquea, se resuelve en navegador por una persona.
- **No se accede a cuentas privadas.** Estas guías usan datos públicos.
- **No se garantiza adjudicación, precio ni fecha.** Todo análisis es probabilístico y fechado.
- **No se sustituye la revisión jurídica.** La elegibilidad final la determina la entidad con el pliego y el RUP.

## Fallo observado: portal bloqueado por WAF

El **2026-12-10**, una petición automatizada a `https://community.secop.gov.co/Public/Tendering/OpportunityDetail/Index?noticeUID=...` devolvió **HTTP 403** con una página **Azure WAF**. No es un fallo del proceso ni un 404: es un control de seguridad del portal.

Qué hacer:

1. Abre el enlace en un navegador humano.
2. Si aparece login o CAPTCHA, resuélvelo tú.
3. No intentes rotar proxies, imitar navegadores ni saltar el control.
4. Si no puedes acceder, reporta “no verificado” y usa el dataset como fuente secundaria.

## Tabla de fallos frecuentes

| Síntoma | Causa probable | Acción |
|---|---|---|
| 403 Azure WAF | Bloqueo a cliente automatizado | Navegador humano; no evadir |
| 401/403 en portal | Sesión no iniciada o sin permiso | Inicia sesión; no compartas credenciales |
| 429 | Throttling de Socrata | Espera, reduce frecuencia, usa `X-App-Token` |
| 400 `type-mismatch` | Comparaste texto con número, o `LIKE` sobre URL | Revisa tipo; usa comillas o filtro en cliente |
| Resultado vacío | Filtro demasiado estricto, NIT con formato distinto, rezago | Prueba variantes; consulta por referencia |
| Conteo distinto entre consultas | Duplicados, filas por fase o actualización | Deduplica y registra fecha/hora |
| `fase` vacía | Dato no reportado | No interpretes como “sin proceso” |
| `adjudicado = 'No'` en proceso viejo | Dato desactualizado o proceso cancelado | Verifica portal y acto |
| Valor 0 o nulo | Dato faltante o no aplicable | No lo uses como precio |
| Fechas que no cuadran | Zona horaria, adenda o fase distinta | Contrasta con cronograma vigente |
| NIT no coincide | Texto vs número, ceros, dígito de verificación | Normaliza y documenta |
| No se puede unir proceso y contrato | No hay llave foránea estable | Cruza por NIT, referencia, fechas y URL |

Las consultas GET a Socrata tienen como máximo **un reintento automático** ante fallos transitorios de transporte o HTTP 502/503/504. No se reintenta un 429 ni se convierte un fallo persistente en una página vacía. Si falla una fuente durante un barrido, conserva las páginas exitosas y registra la fuente, filtros y página fallida.

## Problemas de datos que debes declarar

- **Duplicados exactos**: se observaron IDs de proceso con dos filas idénticas. Deduplica antes de contar.
- **Varias filas por proceso**: fases, lotes o publicaciones. No cuentes filas como procesos.
- **Borradores**: 41.396 filas en estado `Borrador` al 2026-12-10. No son convocatorias públicas.
- **“No Definido”**: aparece en NIT, proveedor, modalidad, estado. No lo trates como dato válido.
- **Campos vacíos**: `fase` vacía en 94.084 filas; `valor_total_adjudicacion` puede ser 0/nulo.
- **Texto libre**: modalidades y estados tienen variantes ortográficas; normaliza con una tabla.
- **Números como texto**: convierte antes de calcular.
- **Fechas sin zona**: *floating timestamps*; no asumas UTC.
- **URL no filtrable**: `urlproceso` es tipo URL; `LIKE` falla.
- **Sin moneda**: los datasets no siempre indican moneda; asume COP solo si el documento lo confirma.
- **Esquema cambiante**: campos y nombres pueden cambiar entre actualizaciones. Valida metadatos antes de automatizar.

## Si el portal no carga

1. Verifica el enlace exacto (`noticeUID`).
2. Prueba la búsqueda pública por entidad o referencia.
3. Busca el proceso en `p6dx-8zbt` y usa `urlproceso`.
4. Consulta el sitio de la entidad.
5. Registra el fallo y la hora; no inventes el contenido.

## Ética y legalidad

- No hagas *scraping* autenticado ni masivo del portal.
- No publiques datos personales innecesarios (Ley 1581 de 2012).
- No presentes acusaciones de colusión o corrupción sin evidencia y contexto.
- No uses esta herramienta para coordinar posturas con competidores.
- Respeta la licencia CC BY-SA 4.0 de los datasets y cita la fuente.

## Plantilla de limitaciones

> Limitaciones: no fue posible verificar el documento X en el portal porque el acceso automatizado devolvió 403/WAF el [fecha/hora]; el dato Y proviene únicamente del dataset `p6dx-8zbt` consultado el [fecha]. No se verificaron adendas posteriores. La conclusión es preliminar.
