FROM python:3.11-slim

WORKDIR /app

# Dependencias
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Codigo y datos
COPY . .

ENV PORT=8000
EXPOSE 8000

# Por defecto levanta el agente principal. El servicio especialista sobrescribe
# el comando (ver docker-compose.yml y render.yaml).
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
