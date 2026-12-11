# Mantenimiento y publicación

## Por qué mantenerlo

Los datasets cambian de esquema, los enlaces se rompen y las normas se modifican. Un repositorio público de investigación debe poder reproducir sus afirmaciones y advertir cuándo quedaron obsoletas.

## Rutina sugerida

### Cada consulta

- Registra la fecha/hora y el `rowsUpdatedAt` del dataset.
- Guarda la consulta exacta y el filtro.
- Anota la versión del pliego o adenda.

### Mensual

- [ ] Verificar `rowsUpdatedAt` de `p6dx-8zbt`, `jbjy-vk9h`, `f789-7hwg`, `qddk-cgux`, `rpmr-utcd`.
- [ ] Verificar que los campos usados sigan existiendo (`/api/views/<ID>.json`).
- [ ] Revisar enlaces oficiales caídos.
- [ ] Ejecutar `secop sources` y `secop --help` si el CLI está instalado.
- [ ] Validar que las skills sigan cargando (`opencode` / `opencode mcp list` si aplica).

### Trimestral

- [ ] Revisar cambios normativos (Ley 80, Ley 1150, Decreto 1082, MiPymes).
- [ ] Actualizar conteos y ejemplos.
- [ ] Revisar si hay nuevos datasets oficiales.
- [ ] Revisar que no se hayan filtrado datos personales o privados.

## Cambios de esquema

Si un campo desaparece o cambia de tipo:

1. No “arregles” la documentación con suposiciones.
2. Registra el cambio con fecha y fuente.
3. Actualiza consultas y plantillas.
4. Versiona el cambio en el changelog.
5. Si el cambio es incompatible, marca la guía como “requiere actualización”.

## Checklist antes de publicar en GitHub

- [ ] `README.md` enlaza estas guías y explica el alcance (lo mantiene el responsable del repo).
- [ ] No hay tokens, contraseñas, `.env`, credenciales ni rutas privadas.
- [ ] No hay datos de Novavida ni de terceros privados.
- [ ] No hay datos personales innecesarios (cédulas, correos, teléfonos).
- [ ] Los ejemplos usan IDs y NIT ficticios.
- [ ] Los enlaces oficiales fueron probados en navegador.
- [ ] Las skills tienen `name` y `description` claros y rutas relativas correctas.
- [ ] Las plantillas CSV abren sin errores y usan encabezados estables.
- [ ] La licencia del repo está definida y no contradice CC BY-SA 4.0 de los datos.
- [ ] El changelog indica la fecha de verificación.
- [ ] Se advierte que no hay garantía de adjudicación ni asesoría legal.

## Convención de versiones

- `v0.x`: borrador, esquemas pueden cambiar.
- `v1.0`: guías y plantillas estables; fuentes verificadas.
- Cambios menores: correcciones de enlaces, ejemplos, redacción.
- Cambios mayores: nuevo esquema de datos, nueva normativa, cambios de CLI/MCP.

## Lenguaje responsable

- “El dataset reporta…”, no “el proceso vale…”.
- “Fecha observada al…”, no “fecha segura”.
- “Indicio”, no “prueba de corrupción”.
- “No fue posible verificar”, no silencio.
- “Sugerencia”, no “decisión automática”.

## Contribuciones

Acepta correcciones con fuente oficial y fecha. Rechaza cambios que:

- automaticen postulaciones o evadan CAPTCHA;
- publiquen datos personales;
- presenten inferencias como hechos;
- eliminen advertencias de límites.
