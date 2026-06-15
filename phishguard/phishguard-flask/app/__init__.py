"""
Flask App Factory
"""
import os
from flask import Flask, send_from_directory
from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate
from flask_jwt_extended import JWTManager
from flask_mail import Mail
from flask_cors import CORS
from werkzeug.middleware.proxy_fix import ProxyFix

db      = SQLAlchemy()
migrate = Migrate()
jwt     = JWTManager()
mail    = Mail()


def create_app():
    app = Flask(__name__, static_folder="static", static_url_path="")
    # Trust 1 level of proxy (Docker / nginx) so X-Forwarded-For gives real client IPs
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    # ── Load config ───────────────────────────────────────
    from app.config import Config
    app.config.from_object(Config)

    # ── Extensions ────────────────────────────────────────
    db.init_app(app)
    migrate.init_app(app, db)
    jwt.init_app(app)
    mail.init_app(app)

    CORS(app,
         origins=app.config["CORS_ORIGINS"],
         supports_credentials=True,
         allow_headers=["Content-Type", "Authorization"],
         methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"])

    # ── Import models so Migrate can see them ─────────────
    from app import models  # noqa: F401

    # ── Register blueprints ───────────────────────────────
    from app.auth.routes         import auth_bp
    from app.campaigns.routes    import campaigns_bp
    from app.templates_api.routes import templates_bp
    from app.tracking.routes     import tracking_bp
    from app.training.routes     import training_bp
    from app.notifications.routes import notifications_bp
    from app.admin_resource.routes import admin_resource_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(campaigns_bp)
    app.register_blueprint(templates_bp)
    app.register_blueprint(tracking_bp)
    app.register_blueprint(training_bp)
    app.register_blueprint(notifications_bp)
    app.register_blueprint(admin_resource_bp)

    # ── Create DB tables + seed data ─────────────────────
    with app.app_context():
        db.create_all()
        from app.seed import seed_data
        seed_data()

    # ── APScheduler (send pending emails every 60s) ───────
    from app.scheduler import start_scheduler
    start_scheduler(app)

    # ── Serve Vue SPA for all non-API routes ──────────────
    @app.route("/", defaults={"path": ""})
    @app.route("/<path:path>")
    def serve_spa(path):
        static_dir = os.path.join(app.root_path, "static")
        if path and os.path.exists(os.path.join(static_dir, path)):
            return send_from_directory(static_dir, path)
        return send_from_directory(static_dir, "index.html")

    # ── Global error handlers ────────────────────────────
    @app.errorhandler(404)
    def not_found(e):
        # For API paths return JSON; for everything else serve SPA
        return send_from_directory(os.path.join(app.root_path, "static"), "index.html")

    @app.errorhandler(500)
    def server_error(e):
        return {"error": "Internal server error"}, 500

    return app
