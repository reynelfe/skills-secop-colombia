# Elegibilidad: reglas y puertas

> Guía de investigación, no concepto jurídico. La decisión final es del pliego, el RUP y la entidad.

## RUP

| Situación | ¿Exigible? |
|---|---|
| Licitación, selección abreviada, concurso de méritos (EGCAP) | Sí, regla general |
| Mínima cuantía | No; verificación directa |
| Contratación directa | No |
| Salud, enajenación, bolsas agropecuarias, concesiones | No |
| EICE/EM con objeto industrial/comercial | No |
| Entidad de régimen especial | No obligatorio; puede pedirlo |
| Extranjero sin domicilio/sucursal | No; verificación directa |

Revisa: vigencia, renovación antes del quinto día hábil de abril, firmeza, NIT, códigos UNSPSC, valores en SMMLV, indicadores y anotación de renovación.

## Experiencia

- Regla general: habilitante, no puntuable (Ley 1150/2007, art. 5, num. 1).
- Excepción: consultores pueden tener experiencia específica del oferente/equipo como factor de calificación (art. 5, num. 4; Decreto 1082/2015, art. 2.2.1.2.1.3.2).
- UNSPSC de tercer nivel y valores en SMMLV.
- Experiencia personal; proponente plural según pliego.
- Sociedades nuevas: experiencia de socios si se inscribió oportunamente en RUP.
- Debe ser ejecutada y recibida; certificados describen objeto y valor.

## MiPyme

- Tamaño por ingresos ordinarios anuales en UVT y sector (Decreto 957/2019), no por empleados.
- Manufactura: 23.563 / 204.995 / 1.736.565 UVT.
- Servicios: 32.988 / 131.951 / 483.034 UVT.
- Comercio: 44.769 / 431.196 / 2.160.692 UVT.
- Convocatoria limitada: < USD 125.000; dos MiPymes colombianas con ≥1 año; solicitud ≥1 día hábil antes de apertura; posible límite territorial.
- Criterios diferenciales y desempate según pliego (Ley 2069/2020, arts. 31 y 35).
- `es_pyme` del dataset es declarativo; no sustituye certificación.

## Alcance

Revisa objeto, UNSPSC, lotes, plazo, lugar, garantías, subcontratación, evaluación, desempate y minuta. Un alcance inviable es un NO GO aunque el RUP cumpla.

## Puertas

| Puerta | Criterio | Fuente |
|---|---|---|
| Proceso vivo | Publicado, no borrador, cierre futuro | Portal + `p6dx` |
| RUP | Vigente/en firme y aplicable | Certificado |
| Experiencia | Códigos/valores/documentos | RUP + pliego |
| Capacidad | Financiera/organizacional/residual | RUP + cálculo |
| MiPyme | Acredita tamaño/beneficio | Certificado |
| Alcance | Ejecutable en plazo/lugar/garantías | Pliego |
| Tiempo | Alcanza para preparar y presentar | Cronograma |
| Legal/ético | Sin inhabilidad/conflicto | Declaraciones |

Si falla una puerta crítica: **NO GO**. Si falta evidencia: **GO CONDICIONADO** solo si es subsanable antes del cierre y lo confirma un humano.

## Señales de alerta

- Requisito que solo un competidor puede cumplir.
- Código UNSPSC que no está en el RUP.
- Adenda cerca del cierre que cambia requisitos.
- Garantías/penalidades desproporcionadas.
- Plazo insuficiente para certificados o garantías.
- Valor justo en un umbral (mínima cuantía/MiPyme).
- Un solo oferente o cero ofertas en procesos similares.

Reporta hechos y fuentes; no acuses.
