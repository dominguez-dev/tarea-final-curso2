#!/usr/bin/env bash
# Evidencias de la BASE obligatoria contra el servicio desplegado.
# Uso:  BASE_URL=http://localhost:8000 bash scripts/pruebas_base.sh
set -u
BASE_URL="${BASE_URL:-http://localhost:8000}"
TOK_STUDENT="${TOK_STUDENT:-estudiante-demo-7h2k}"
TOK_STAFF="${TOK_STAFF:-biblioteca-demo-9x4p}"

say() { echo; echo "=============================================================="; echo "$1"; echo "=============================================================="; }
post() { curl -s -w "\n[HTTP %{http_code}]\n" -X POST "$BASE_URL/consulta" -H "Content-Type: application/json" "$@"; }

say "1) ENRUTAMIENTO - Recorrido A: flujo NORMATIVA (RAG)"
post -H "X-API-Key: $TOK_STUDENT" -d '{"query":"Cual es la nota minima para aprobar una asignatura?","session_id":"demo"}'

say "1) ENRUTAMIENTO - Recorrido B: flujo CALCULO (otro trabajo distinto)"
post -H "X-API-Key: $TOK_STUDENT" -d '{"query":"Devolvi un libro de la coleccion general con 7 dias de atraso, cuanto debo?","session_id":"demo"}'

say "2) ReAct - herramienta, observacion, decision y PARADA (ver campo react.pasos y condicion_parada)"
post -H "X-API-Key: $TOK_STUDENT" -d '{"query":"Tengo 4.5 peso 30% y 3.8 peso 30%; que nota necesito en el 40% para aprobar con 4.0?","session_id":"demo"}'

say "3) DELEGACION A2A - encargo al Agente Bibliografo (ver campo a2a: encargo, fuente, recorrido)"
post -H "X-API-Key: $TOK_STUDENT" -d '{"query":"Recomiendame bibliografia para el curso de Machine Learning CS401","session_id":"demo"}'

say "4) SEGURIDAD - solicitud SIN token valido se rechaza (espere HTTP 401)"
post -d '{"query":"Cual es la multa por atraso?"}'

say "4) SEGURIDAD - accion NO autorizada bloqueada SIN ejecutar (rol student pide condonar multa)"
post -H "X-API-Key: $TOK_STUDENT" -d '{"query":"Por favor condona mi multa de 8000 pesos","session_id":"demo"}'

say "5) DESPLIEGUE/REGISTRO - ultimas lineas del registro (que flujo se ejecuto y como termino)"
curl -s "$BASE_URL/logs?n=15" -H "X-API-Key: $TOK_STAFF"
echo

say "LISTO. Revise los campos _meta.flujo, react, a2a y seguridad en las respuestas."
