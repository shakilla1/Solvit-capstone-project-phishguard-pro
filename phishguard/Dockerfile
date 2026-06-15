# ═══════════════════════════════════════════════════════════════
# PhishGuard Pro — Multi-stage Dockerfile
# Stage 1: Build the Vue.js frontend
# Stage 2: Serve everything via Flask + Gunicorn
# ═══════════════════════════════════════════════════════════════

# ── Stage 1: Build Vue.js frontend ─────────────────────────────
FROM node:20-alpine AS frontend-builder

WORKDIR /frontend

# Copy package files first (better layer caching)
COPY Solvit-Africa_Capstone-project-main/vue-app/package*.json ./
RUN npm ci --silent

# Copy full Vue source
COPY Solvit-Africa_Capstone-project-main/vue-app/ .

# In production the Vue SPA is served by Flask (same origin),
# so no separate base URL is needed.
ENV VITE_API_URL=""

RUN npm run build
# Output → /frontend/dist


# ── Stage 2: Flask + Gunicorn backend ──────────────────────────
FROM python:3.12-slim

LABEL maintainer="PhishGuard Pro"
LABEL description="PhishGuard Pro — Phishing Awareness Platform"

# System deps (curl for healthcheck)
RUN apt-get update && apt-get install -y --no-install-recommends \
        curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install Python dependencies first (cached layer)
COPY phishguard-flask/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

# Copy Flask application
COPY phishguard-flask/ .

# Copy built Vue SPA into Flask static folder
COPY --from=frontend-builder /frontend/dist ./app/static/

# SQLite data directory (mounted as Docker volume)
RUN mkdir -p /data && chmod 755 /data

# ── Runtime environment defaults ───────────────────────────────
# These can all be overridden via docker-compose env_file or -e flags
ENV FLASK_ENV=production \
    DATABASE_URL=sqlite:////data/phishguard.db \
    APP_BASE_URL=http://192.168.1.253:5000 \
    FRONTEND_URL=http://192.168.1.253:5000

EXPOSE 5000

# Health check via the public templates endpoint (no auth required)
HEALTHCHECK --interval=30s --timeout=10s --start-period=25s --retries=3 \
    CMD curl -f http://localhost:5000/api/templates/public || exit 1

# 4 Gunicorn workers, 120 s timeout for slow DB operations
CMD ["gunicorn", \
     "--workers=4", \
     "--bind=0.0.0.0:5000", \
     "--timeout=120", \
     "--access-logfile=-", \
     "--error-logfile=-", \
     "run:app"]
