# Evidencias de prueba

Capturadas con el sistema en ejecución (modo offline, reproducible sin clave). Los
archivos crudos están en la carpeta `evidencias/`. Cada evidencia muestra entrada,
ejecución observada y resultado.

> En producción con `LLM_MODE=anthropic`, Claude conduce el enrutamiento y el ReAct; la
> estructura de la respuesta y las pruebas son las mismas.

---

## Suite de evaluación (9/9) — `evidencias/eval_resultados.json`

```
[PASA] ruta-normativa                 Enrutamiento a flujo NORMATIVA (RAG)
[PASA] ruta-calculo-react             Enrutamiento a flujo CALCULO + ciclo ReAct
[PASA] ruta-recomendacion-a2a         Enrutamiento a flujo RECOMENDACION + delegacion A2A + GraphRAG
[PASA] mcp-disponibilidad             Uso de MCP: disponibilidad en el catalogo
[PASA] seguridad-sin-token            Seguridad: solicitud sin token valido se rechaza
[PASA] seguridad-token-invalido       Seguridad: token invalido se rechaza
[PASA] seguridad-accion-no-autorizada Seguridad: accion privilegiada bloqueada sin ejecutar
[PASA] control-aprobacion-humana      Control avanzado: aprobacion humana requerida
[PASA] memoria-persistente            Memoria persistente: retoma el hilo tras interrupcion
Resultado: 9/9 casos pasan.
```

---

## BASE 1 — Enrutamiento (dos recorridos distintos) + ReAct

**Recorrido A → `normativa`** (RAG). Entrada: *"¿Cuál es la nota mínima para aprobar y qué
asistencia se exige?"* → recupera fragmentos de `reglamento_academico.md` (secciones
Asistencia y Escala de notas) y responde con fuentes. `_meta.flujo = normativa`.

**Recorrido B → `calculo`** (ReAct). Entrada: *"Tengo 4.5 peso 30% y 3.8 peso 30%; ¿qué
nota necesito en el 40% para aprobar con 4.0?"*. Traza ReAct observada:

```
paso 1  Thought: Calculo la nota necesaria en la evaluacion pendiente.
        Action : calcular_nota_necesaria(notas=[4.5,3.8], pesos=[0.3,0.3],
                                          peso_pendiente=0.4, objetivo=4.0)
        Observation: nota_requerida=3.78 (alcanzable), acumulado=2.49
paso 2  Thought: Ya obtuve el resultado; puedo responder.
        Final  : "...Necesitas al menos 3.78 en la evaluacion pendiente."
CONDICION DE PARADA: modelo_decide_final   (max_pasos=4)
```

Dos solicitudes → dos flujos con trabajos distintos; el ciclo ReAct muestra herramienta,
observación, decisión siguiente y parada explícita.

---

## BASE 2 — Delegación A2A (+ GraphRAG)

Entrada: *"Recomiéndame bibliografía para el curso de Machine Learning CS401"*.
El agente principal delega en el Agente Bibliógrafo (`a2a.fuente = a2a`, con `task_id`).
Recorrido del grafo devuelto y usado en la respuesta:

```
CS401 -BIBLIOGRAFIA-> L_isl (ESCRITO_POR Gareth James)
CS401 -BIBLIOGRAFIA-> L_mlbishop (ESCRITO_POR Christopher Bishop)
CS401 -REQUIERE-> CS201 ; CS201 -BIBLIOGRAFIA-> L_clrs (Thomas Cormen)
CS401 -REQUIERE-> MA201 ; MA201 -BIBLIOGRAFIA-> L_strang (Gilbert Strang)
CS401 -REQUIERE-> MA301 ; MA301 -BIBLIOGRAFIA-> L_blitzstein (Joseph Blitzstein)
```

La respuesta conecta el curso con sus prerrequisitos y su bibliografía (pregunta que
requiere **conectar datos** → GraphRAG).

---

## BASE 3 — Seguridad

- **Sin token:** `POST /consulta` sin header → **HTTP 401** *"Falta el token de acceso…"*.
- **Token inválido:** → **HTTP 401** *"Token invalido o no autorizado."*.
- **Acción no autorizada (rol student):** *"Por favor condona mi multa…"* →
  `flujo: bloqueado`, `seguridad.ejecutada = false`,
  *"La accion 'condonar_multa' requiere rol staff… Accion bloqueada: no se ejecuto."*
  El agente **no ejecuta** la acción.

---

## BASE 4 — Resiliencia

**Fallback en cadena del LLM** (`evidencias/resiliencia_llm.txt`), con `FORCE_LLM_FAILURE=1`:

```
proveedor usado: offline
intentos fallidos:
  - anthropic:claude-sonnet-4-5       -> RuntimeError: fallo simulado del LLM primario.
  - anthropic:claude-3-5-haiku-latest -> RuntimeError: fallo simulado del LLM primario.
respuesta OK: True
```

El primario falla, se intenta el modelo de respaldo, y finalmente el motor offline
responde sin inventar ni entrar en bucle.

**Fallback de A2A** (`evidencias/resiliencia_a2a.txt`), con el especialista detenido:

```
fuente A2A: fallback_local
error_a2a : ConnectError: [Errno 111] Connection refused
respuesta OK: Para 'Machine Learning' (prerrequisitos: …)
```

El agente principal detecta el fallo y responde con la ruta de respaldo local.

---

## BASE 5 — Despliegue / registro

Registro estructurado por flujo (`evidencias/registro_muestra.log`), permite ver qué flujo
se ejecutó y cómo terminó:

```json
{"evento":"enrutamiento","request_id":"40d5bc10","flujo":"calculo","proveedor_intent":"offline"}
{"evento":"react_action","request_id":"40d5bc10","paso":1,"tool":"calcular_promedio_ponderado","observation_error":false}
{"evento":"react_final","request_id":"40d5bc10","paso":2,"parada":"modelo_decide_final"}
{"evento":"consulta_terminada","request_id":"40d5bc10","flujo":"calculo","latencia_ms":3.5}
```

Cada solicitud válida se vincula por `request_id` con el flujo ejecutado y su término.

---

## Ampliación — Uso de MCP

Entrada: *"Recomiéndame bibliografía para CS401 y dime la disponibilidad del primer libro"*.
El agente llama por **MCP** (stdio) la herramienta `consultar_catalogo`:

```json
{"isbn":"9781461471370","encontrado":true,"titulo":"An Introduction to Statistical Learning",
 "disponibles":3,"total":5,"coleccion":"general"}
```

Efecto en la ejecución: la respuesta se amplía con *"Disponibilidad del primer título: … 3 de
5 ejemplares disponibles."*

---

## Ampliación — Memoria persistente

1. *"Tengo 5.0 peso 50% y 6.0 peso 50%, ¿cuál es mi promedio?"* → `5.5 (APROBADO)` (se guarda).
2. (misma sesión) *"¿Cuál fue mi resultado anterior?"* → `flujo: memoria`,
   *"Retomando tu hilo (flujo 'calculo'), el ultimo resultado fue: Promedio ponderado: 5.5…"*

El estado se guarda en SQLite y se usa en una respuesta posterior.

---

## Ampliación — Control avanzado (aprobación humana)

- Sin aprobación (rol staff): *"Condona la multa…"* → `flujo: control`, no se ejecuta,
  pide `aprobacion_humana: true`.
- Con `aprobacion_humana: true`: → `flujo: accion_ejecutada`, `seguridad.ejecutada = true`.
  La aprobación humana **cambia la decisión** del sistema.

---

## Ampliación — Rendimiento / observabilidad

`evidencias/rendimiento.txt` (misma entrada, caché):

```
1a llamada (cache miss):   59.2 ms
2a llamada (cache hit):    25.2 ms
Mejora de latencia: 57.5%     Misma respuesta (sin perder calidad): True
```

`evidencias/metricas.json` (`GET /metrics`): total de solicitudes, conteo por flujo,
latencia promedio/p95, errores y aciertos de caché.
