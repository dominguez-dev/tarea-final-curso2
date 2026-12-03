# Guía de entrega y cálculo de nota (objetivo 7,0)

La nota parte en 1,0. La base completa suma 3,0 (→ 4,0). Las ampliaciones demostradas
suman hasta +3,0 (→ 7,0). A continuación, cada criterio con **cómo reproducir su prueba**.

## Base obligatoria (3,0 → nota 4,0)

| Pts | Criterio | Cómo se cumple | Reproducir |
|-----|----------|----------------|-----------|
| 1,0 | **Agente principal: enrutamiento y ejecución** | Mismo agente router+worker. Dos solicitudes activan flujos distintos (normativa vs cálculo). ReAct en el flujo de cálculo con parada explícita. | `scripts/pruebas_base.sh` (secciones 1 y 2); campos `_meta.flujo`, `react.pasos`, `react.condicion_parada`. |
| 0,5 | **Delegación A2A** | El flujo de recomendación encarga la tarea al Agente Bibliógrafo y usa su resultado. | `scripts/pruebas_base.sh` (sección 3); campo `a2a.encargo`, `a2a.recorrido`, `a2a.libros`. |
| 0,5 | **Seguridad** | Token obligatorio (401 sin token); acción privilegiada bloqueada sin ejecutar (403/`flujo:bloqueado`). | `scripts/pruebas_base.sh` (sección 4). |
| 0,5 | **Resiliencia** | Fallback en cadena del LLM y fallback A2A; errores de herramienta manejados; sin bucles infinitos. | `FORCE_LLM_FAILURE=1` (ver abajo) y detener el especialista. |
| 0,5 | **Despliegue** | Servicio desplegado + registro estructurado por flujo. | `GET /logs`; `docs/EVIDENCIAS.md`. |

## Ampliaciones declaradas (+3,0 → nota 7,0)

Se declaran estas cuatro (tope +3,0). Las demás quedan implementadas como respaldo.

| Pts | Ampliación | Prueba | Reproducir |
|-----|-----------|--------|-----------|
| +1,0 | **GraphRAG** | Pregunta que conecta datos (curso→prerrequisitos→bibliografía), recorrido y respuesta respaldada. | `POST /consulta` "bibliografía para CS401"; campo `a2a.recorrido`. |
| +0,5 | **RAG documental** | Fragmentos recuperados, fuentes y uso en la respuesta. | `POST /consulta` normativa; campo `rag.fragmentos` y `fuentes`. |
| +0,5 | **Uso de MCP** | Llamada a herramienta por MCP, resultado y efecto. | `POST /consulta` "…disponibilidad del primer libro"; campo `mcp`. |
| +0,5 | **Memoria persistente** | Estado guardado y uso posterior tras interrumpir. | Dos llamadas con mismo `session_id`; la 2ª recupera el hilo. |

**Ampliaciones de respaldo** (ya implementadas; no se suman por sobre el tope, cubren riesgo
de que alguna de arriba se descuente):

- **Evaluación / control avanzado (+0,5):** conjunto de casos versionado (`eval/casos.yaml`)
  ejecutable (`eval/run_eval.py`) **y** control con **aprobación humana** que cambia la
  decisión (acción privilegiada staff requiere `aprobacion_humana: true`).
- **Rendimiento / observabilidad (+0,5):** comparación antes/después con caché
  (`scripts/comparar_rendimiento.py`, misma entrada, sin perder calidad) y métricas en `/metrics`.

> Al declarar, elige 4 ampliaciones (3,0). Si el equipo prefiere, puede sustituir "Uso de MCP"
> o "Memoria" por "Evaluación avanzada" u "Observabilidad": todas están probadas.

---

## Demostrar la resiliencia

```bash
# 1) Fallback en cadena del LLM (primario→respaldo→offline)
LLM_MODE=anthropic ANTHROPIC_API_KEY=sk-dummy FORCE_LLM_FAILURE=1 \
  uvicorn app.main:app --port 8000
# consulta de normativa → respuesta con proveedor_llm="offline" y resiliencia.intentos_fallidos

# 2) Fallback de A2A (especialista caído)
#   detén el servicio del especialista y envía una recomendación
#   → a2a.fuente="fallback_local" con error_a2a, igual responde
```

---

## Despliegue en Render (paso a paso)

1. Sube este repositorio a GitHub (público o con acceso para el docente).
2. En Render: **New → Blueprint** y apunta al repo (toma `render.yaml`).
3. Se crean dos servicios web (Docker): `asistente-especialista` y `asistente-principal`.
4. Completa las variables marcadas `sync: false`:
   - En ambos: `A2A_INTERNAL_TOKEN` (el **mismo** valor).
   - En el principal: `ANTHROPIC_API_KEY`, `API_TOKENS` (p. ej. `estudiante-xxxx:student,staff-yyyy:staff`).
5. Cuando el especialista tenga URL pública, copia esa URL en `SPECIALIST_URL` del principal
   (p. ej. `https://asistente-especialista.onrender.com`) y vuelve a desplegar el principal.
6. Verifica: `GET https://<principal>.onrender.com/health`.
7. Corre la evaluación contra el despliegue:
   `BASE_URL=https://<principal>.onrender.com python eval/run_eval.py`.

> Nota: en el plan free, el primer request tras inactividad puede tardar unos segundos
> (cold start). El `A2A_TIMEOUT` ya contempla holgura; si el especialista está dormido,
> el fallback A2A mantiene la respuesta.

---

## Checklist de revisión del docente

- [ ] `GET /health` responde en la URL desplegada.
- [ ] Dos solicitudes activan flujos distintos (normativa y cálculo).
- [ ] La traza ReAct muestra herramienta, observación, decisión y parada.
- [ ] La delegación A2A muestra encargo, respuesta del especialista y su uso.
- [ ] Sin token → 401; acción no autorizada → bloqueada sin ejecutar.
- [ ] Un fallo provocado activa el fallback (LLM o A2A) sin inventar.
- [ ] El registro permite ver qué flujo se ejecutó y cómo terminó.
- [ ] Cada ampliación declarada tiene su prueba reproducible.
