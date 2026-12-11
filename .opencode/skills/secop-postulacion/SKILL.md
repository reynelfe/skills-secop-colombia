---
name: SECOP Postulación
description: Evalúa elegibilidad y prepara un go/no-go para un proceso SECOP concreto usando pliego, RUP, experiencia UNSPSC, MiPyme, alcance y precios. Usar cuando ya hay un proceso identificado y se decide si conviene postular; no presenta ofertas.
---

# SECOP Postulación

Skill de **solo lectura y decisión asistida** para evaluar si un proceso concreto es elegible y conveniente. No presenta ofertas, no envía mensajes y no garantiza adjudicación.

## Cuándo usarla

- “¿Cumplimos los requisitos de este proceso?”
- “¿Somos elegibles como MiPyme?”
- “¿Vale la pena postular o es NO GO?”
- “Prepara la matriz de elegibilidad y el checklist.”

Si falta la investigación base (entidad, proceso, competencia, precios), usa primero `secop-investigacion` y consume su ficha/evidencia.

## Reglas duras

1. **No automatices la postulación.** Un humano revisa, firma y presenta en SECOP II.
2. **El pliego vigente manda.** No evalúes con un borrador ni con una versión vieja; verifica adendas.
3. **RUP es plena prueba cuando es exigible.** No sustituyas el certificado por memoria o por el dataset.
4. **Experiencia:** regla general habilitante; excepción de consultores con experiencia específica puntuable (Ley 1150/2007, art. 5, num. 4). Verifica modalidad y pliego.
5. **Fechas:** distingue observado/prescrito. No prometas cierre ni adjudicación.
6. **Sin datos personales innecesarios** ni datos privados de Novavida.
7. **Veredicto con evidencia.** Si falta un dato crítico, es “por verificar”, no “cumple”.

## Rutas

- `references/...` es relativo a esta skill.
- `docs/...` y `templates/...` son relativos a la raíz del proyecto: desde esta skill, `../../../docs/...` y `../../../templates/...`.

## Flujo

1. **Congela la versión**: proceso `CO1.REQ`, `noticeUID`, pliego definitivo, última adenda y fecha/hora.
2. **Extrae requisitos** del pliego: habilitantes, evaluación, desempate, garantías, alcance, lotes, plazo y lugar.
3. **RUP**: vigencia, renovación, firmeza, NIT, códigos UNSPSC, valores en SMMLV, indicadores. Si no es exigible (mínima cuantía, contratación directa, etc.), verifica la acreditación alternativa.
4. **Experiencia**: códigos y valores mínimos; general vs específica; proponente plural; sociedades nuevas; documentos.
5. **Capacidad**: financiera, organizacional y residual (obra); garantías.
6. **MiPyme**: tamaño por UVT/sector; convocatoria limitada; criterios diferenciales/desempate; acreditación.
7. **Alcance**: objeto, lotes, plazo, lugar, subcontratación, garantías, minuta. Marca inviabilidades.
8. **Precio/competencia**: usa la matriz de precios y el informe de investigación; declara moneda, unidad y muestra.
9. **Puertas**: aplica la matriz de `references/elegibilidad.md`. Si falla una crítica, **NO GO**.
10. **Entrega**: matriz, checklist, informe y preguntas abiertas. Handoff a revisión humana.

## Puertas críticas

| Puerta | Falla si… | Evidencia |
|---|---|---|
| Proceso vivo | Es borrador, cancelado o cerrado | Portal + `p6dx` |
| RUP | No está vigente/en firme o no cubre el código | Certificado RUP |
| Experiencia | No cumple código/valor/documento | RUP + certificados |
| Capacidad | No cumple indicadores/residual | RUP/cálculo |
| MiPyme | No acredita tamaño o límite | Certificado/RUP |
| Alcance | Plazo/lugar/garantías inviables | Pliego |
| Tiempo | No alcanza para preparar/presentar | Cronograma |
| Ética/legal | Conflicto de interés o inhabilidad | Declaraciones |

## Entregables

- `templates/matriz-elegibilidad.csv`
- `templates/checklist-postulacion.md`
- `templates/matriz-precios.csv`
- `templates/informe-investigacion.md`
- Actualizar `templates/ficha-proceso.md` y `templates/registro-evidencias.csv`.

## Referencias

- `references/elegibilidad.md`: RUP, UNSPSC, MiPyme, alcance, puertas.
- `references/checklist.md`: checklist operativo.
- `docs/05-elegibilidad.md`, `docs/02-ciclo-de-vida.md`, `docs/06-triangulacion-evidencia.md`, `docs/07-fallos-y-limites.md`, `docs/11-normativa.md`.

## Interoperabilidad

Consume la ficha y el registro de evidencias de `secop-investigacion`. Si detectas un vacío de investigación (competencia, precios, identidad), devuélvelo a `secop-investigacion` antes de emitir el veredicto.
