# Paso a paso para principiantes — Subir a GitHub y desplegar en Render

Esta guía asume que **nunca** has hecho esto. Sigue los pasos en orden. Tiempo aproximado:
30–45 minutos. Si algo falla, no borres nada: relee el paso.

Hay **dos grandes tareas**:
- **Tarea A — GitHub:** poner el código en internet (en un repositorio). *Esto Claude ya lo
  puede hacer por ti si tu GitHub está conectado; igual te dejo cómo revisarlo.*
- **Tarea B — Render:** encender el servicio para que el docente lo pueda probar. *Esto lo
  haces tú porque requiere tu cuenta de Render.*

---

## Conceptos mínimos (30 segundos)

- **Repositorio (repo):** una carpeta de tu proyecto guardada en GitHub.
- **Desplegar:** poner el programa a funcionar en un servidor con una dirección web (URL).
- **Variable de entorno:** un dato de configuración (como una contraseña) que se guarda en el
  servidor, **no** en el código.
- **Token:** una clave para entrar al servicio. Hay dos roles: `student` y `staff`.

---

## TAREA A — GitHub

### Opción 1 (la más fácil): deja que Claude cree el repo
Si tu GitHub está conectado, Claude crea el repositorio y sube todos los archivos por ti.
Solo tienes que decirle el **nombre** del repo y si lo quieres **público** o **privado**.
Luego salta directo a la **Tarea B**.

### Opción 2 (manual, si prefieres hacerlo tú)
1. Entra a https://github.com e inicia sesión (o crea una cuenta gratis).
2. Arriba a la derecha, clic en **+** → **New repository**.
3. En **Repository name** escribe por ejemplo `asistente-academico-multiagente`.
4. Elige **Public** (recomendado, así el docente lo ve) o **Private**.
5. **No** marques "Add a README" (ya tienes uno). Clic en **Create repository**.
6. Instala Git si no lo tienes: https://git-scm.com/downloads
7. Descomprime el `.zip` del proyecto en una carpeta. Abre una terminal **dentro** de esa
   carpeta (la que contiene `README.md`) y ejecuta, una línea a la vez:

```bash
git init
git add .
git commit -m "Tarea final Curso 2: sistema multiagente"
git branch -M main
git remote add origin https://github.com/TU_USUARIO/asistente-academico-multiagente.git
git push -u origin main
```

> Reemplaza `TU_USUARIO` por tu usuario de GitHub. Si te pide usuario y contraseña, la
> "contraseña" es un **token personal** de GitHub (Settings → Developer settings → Personal
> access tokens). Con la Opción 1 te ahorras todo esto.

8. Recarga la página del repo en GitHub: deberías ver todos los archivos.

---

## TAREA B — Desplegar en Render (lo haces tú)

### B.1 Crear la cuenta y conectar GitHub
1. Entra a https://render.com → **Get Started** y regístrate **con GitHub** (botón "GitHub").
2. Autoriza a Render a ver tus repositorios cuando te lo pida.

### B.2 Conseguir tu clave de Anthropic (para que el agente use Claude)
1. Entra a https://console.anthropic.com → inicia sesión.
2. Menú **API Keys** → **Create Key** → copia la clave (empieza con `sk-ant-...`).
3. Guárdala en un lugar seguro. **No la pegues en el código ni en GitHub.**

> Si no tienes saldo/clave aún, el sistema igual funciona en "modo offline" para las pruebas,
> pero para la nota conviene usar Claude. Puedes cargar un monto mínimo en la consola.

### B.3 Desplegar con el Blueprint (crea los 2 servicios de una vez)
1. En Render, clic en **New +** (arriba a la derecha) → **Blueprint**.
2. Selecciona tu repositorio `asistente-academico-multiagente` → **Connect**.
3. Render leerá el archivo `render.yaml` y mostrará **dos servicios**:
   `asistente-especialista` y `asistente-principal`. Clic en **Apply**.
4. Te pedirá completar las variables marcadas. Complétalas así:

**En `asistente-especialista`:**
| Variable | Qué poner |
|----------|-----------|
| `A2A_INTERNAL_TOKEN` | Inventa una clave larga, p. ej. `a2a-7Kd92Lm4Qp8`. **Anótala.** |

**En `asistente-principal`:**
| Variable | Qué poner |
|----------|-----------|
| `ANTHROPIC_API_KEY` | Tu clave `sk-ant-...` del paso B.2 |
| `API_TOKENS` | `estudiante-7h2k9:student,staff-9x4p2:staff` (invéntalas largas; **anótalas**) |
| `A2A_INTERNAL_TOKEN` | **La misma** que pusiste en el especialista |
| `SPECIALIST_URL` | Déjala vacía o cualquier valor por ahora; la corriges en B.4 |

5. Clic en **Apply / Create**. Render construirá ambos servicios (tarda unos minutos).
   Cuando terminen, cada uno tendrá una URL tipo `https://asistente-xxxx.onrender.com`.

### B.4 Conectar el principal con el especialista
1. Abre el servicio **`asistente-especialista`** en Render y **copia su URL**
   (p. ej. `https://asistente-especialista.onrender.com`).
2. Abre **`asistente-principal`** → pestaña **Environment** → edita `SPECIALIST_URL` y pega
   esa URL. **Save Changes**. Render volverá a desplegar el principal.

### B.5 Comprobar que funciona
1. Abre en el navegador: `https://TU-PRINCIPAL.onrender.com/health`
   → debe responder `{"status":"ok", ...}`.
2. Prueba una consulta real. En tu computador, en una terminal:

```bash
curl -X POST https://TU-PRINCIPAL.onrender.com/consulta \
  -H "X-API-Key: estudiante-7h2k9" -H "Content-Type: application/json" \
  -d '{"query":"¿Cuál es la nota mínima para aprobar?","session_id":"s1"}'
```

> La primera consulta puede tardar ~30 s si el servicio estaba "dormido" (plan gratuito).
> Vuelve a intentar y responderá rápido.

3. (Opcional) Corre la evaluación completa contra tu servicio:
```bash
# dentro de la carpeta del proyecto, con el .env configurado con BASE_URL
BASE_URL=https://TU-PRINCIPAL.onrender.com python eval/run_eval.py
```

---

## TAREA C — Entregar al docente

Prepara un correo o la entrega con:
1. **Link del repositorio** de GitHub.
2. **URL del servicio** desplegado (la del principal).
3. **Credenciales de prueba** (los dos tokens que inventaste: student y staff) y el nombre del
   header: `X-API-Key`. *Estas van en el correo/entrega, NO en el repositorio.*
4. El **Informe** (`docs/Informe_Tarea_Final.pdf`), completando los campos de integrantes,
   link del repo y URL del servicio en la portada.
5. Menciona que las pruebas están en `docs/EVIDENCIAS.md` y que la evaluación pasa 9/9.

---

## Problemas típicos

- **"Build failed" en Render:** revisa que subiste *todos* los archivos (incluido `Dockerfile`
  y `requirements.txt`). Abre los *Logs* del servicio para ver el error.
- **El principal responde pero la recomendación dice "fallback_local":** el especialista está
  dormido o `SPECIALIST_URL` está mal. Revisa el paso B.4. (Aun así responde: eso es la
  resiliencia funcionando.)
- **401 Unauthorized:** falta el header `X-API-Key` o el token no coincide con `API_TOKENS`.
- **Tarda mucho la 1.ª vez:** es el "cold start" del plan gratuito. Es normal.
