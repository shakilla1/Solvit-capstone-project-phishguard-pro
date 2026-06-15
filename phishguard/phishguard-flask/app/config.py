import os
from datetime import timedelta
from dotenv import load_dotenv

load_dotenv()

class Config:
    # ── Core ──────────────────────────────────────────────
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-change-me")
    FLASK_ENV  = os.getenv("FLASK_ENV", "development")

    # ── Database ──────────────────────────────────────────
    SQLALCHEMY_DATABASE_URI     = os.getenv("DATABASE_URL", "sqlite:///phishguard.db")
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # ── JWT ───────────────────────────────────────────────
    JWT_SECRET_KEY                 = os.getenv("JWT_SECRET_KEY", "jwt-secret-change-me")
    JWT_ACCESS_TOKEN_EXPIRES       = timedelta(minutes=int(os.getenv("JWT_ACCESS_TOKEN_EXPIRES_MINUTES", 60)))
    JWT_REFRESH_TOKEN_EXPIRES      = timedelta(days=int(os.getenv("JWT_REFRESH_TOKEN_EXPIRES_DAYS", 7)))
    JWT_TOKEN_LOCATION             = ["headers"]
    JWT_HEADER_NAME                = "Authorization"
    JWT_HEADER_TYPE                = "Bearer"

    # ── Mail ──────────────────────────────────────────────
    MAIL_ENABLED   = os.getenv("MAIL_ENABLED", "false").lower() == "true"
    MAIL_SERVER    = os.getenv("MAIL_SERVER", "smtp.gmail.com")
    MAIL_PORT      = int(os.getenv("MAIL_PORT", 587))
    MAIL_USE_TLS   = os.getenv("MAIL_USE_TLS", "true").lower() == "true"
    MAIL_USERNAME  = os.getenv("MAIL_USERNAME", "")
    MAIL_PASSWORD  = os.getenv("MAIL_PASSWORD", "")
    MAIL_DEFAULT_SENDER = os.getenv("MAIL_FROM", os.getenv("MAIL_USERNAME", "noreply@phishguard.com"))

    # ── App URLs ─────────────────────────────────────────
    APP_BASE_URL  = os.getenv("APP_BASE_URL", "http://192.168.1.253:5000")
    FRONTEND_URL  = os.getenv("FRONTEND_URL", "http://192.168.1.253:5000")

    # ── Seeded Admin ──────────────────────────────────────
    ADMIN_EMAIL     = os.getenv("ADMIN_EMAIL", "admin@phishguard.com")
    ADMIN_PASSWORD  = os.getenv("ADMIN_PASSWORD", "Admin@1234")
    ADMIN_FULL_NAME = os.getenv("ADMIN_FULL_NAME", "PhishGuard Admin")
    ADMIN_ORG_NAME  = os.getenv("ADMIN_ORG_NAME", "PhishGuard Pro")

    # ── Security ──────────────────────────────────────────
    MAX_LOGIN_ATTEMPTS = int(os.getenv("MAX_LOGIN_ATTEMPTS", 5))
    LOCKOUT_MINUTES    = int(os.getenv("LOCKOUT_MINUTES", 15))

    # ── CORS ──────────────────────────────────────────────
    CORS_ORIGINS = os.getenv("CORS_ORIGINS", "http://192.168.1.253:5000,http://localhost:5000,http://localhost:5173").split(",")
