# Ampliación: Flujo adicional A2A con n8n (+1,0)

Este flujo agrega un **caso nuevo** (gestión de trámites académicos) resuelto por un
**agente ejecutado en n8n**, al que el agente principal le encarga la tarea por **A2A** y
usa el resultado. No rehace la delegación obligatoria (esa va al Agente Bibliógrafo); es un
caso distinto, como exige la pauta.

## Cómo funciona
1. El usuario pide un trámite (ej.: *"Quiero solicitar un certificado de alumno regular"*).
2. El agente principal enruta al flujo `tramite` y envía un encargo A2A (JSON con
   `task_id`, `skill`, `message`) al **webhook de n8n**.
3. El workflow de n8n procesa el trámite (determina el tipo, genera un número de ticket,
   lista documentos requeridos y plazo) y responde con un artefacto.
4. El agente principal usa esa respuesta. Si n8n no responde, hay fallback con mensaje claro.

## Puesta en marcha (una sola vez)
1. Crea una cuenta en **https://n8n.io** (opción cloud, prueba gratis) e inicia sesión.
2. Menú **Workflows → Import from File** y sube `n8n/workflow_tramite.json`.
3. Abre el workflow importado y haz clic en **Active** (arriba a la derecha) para activarlo.
4. Abre el nodo **Webhook A2A** y copia la **Production URL** (algo como
   `https://TUCUENTA.app.n8n.cloud/webhook/tramite-a2a`).
5. En Render, en el servicio **asistente-principal** → **Environment**, agrega:
   - `N8N_A2A_URL` = esa Production URL
   Guarda (Render vuelve a desplegar).

## Prueba (evidencia de la ampliación)
En `https://asistente-principal.onrender.com/docs` → POST /consulta → Try it out →
x-api-key `estudiante-9k2m`:
```
{"query":"Quiero solicitar un certificado de alumno regular","session_id":"n8n"}
```
En la respuesta verás:
- **Encargo:** `n8n.encargo` (lo que se envió a n8n).
- **Resultado:** `n8n.fuente = "n8n"` y `n8n.data` con `ticket`, `documentos_requeridos`,
  `plazo_dias` y `procesado_por: "n8n"`.
- **Uso:** el texto de `respuesta` incorpora el resultado de n8n.

Para la **ejecución en n8n**: en n8n, pestaña **Executions**, verás la ejecución registrada
(entrada recibida y salida devuelta). Captura esa pantalla como evidencia.

Otros casos que reconoce: *beca* (`postulacion_beca`), *certificado de egreso*
(`certificado_de_egreso`), *concentración de notas* (`concentracion_de_notas`).
