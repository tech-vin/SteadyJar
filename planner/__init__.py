import os
from datetime import datetime

from flask import Flask, jsonify, redirect, request, url_for
from flask_talisman import Talisman
from werkzeug.middleware.proxy_fix import ProxyFix

from .config import DEFAULT_SECRET_KEY, IS_PRODUCTION, Config
from .extensions import csrf, db, limiter, login_manager


def create_app(config_class=Config):
    project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    app = Flask(
        __name__,
        instance_relative_config=True,
        template_folder=os.path.join(project_root, "templates"),
        static_folder=os.path.join(project_root, "static"),
    )
    app.config.from_object(config_class)

    if IS_PRODUCTION and app.config["SECRET_KEY"] == DEFAULT_SECRET_KEY:
        raise RuntimeError(
            "SECRET_KEY is not set. Generate one with "
            "`python -c \"import secrets; print(secrets.token_hex(32))\"` "
            "and set it as the SECRET_KEY environment variable before running "
            "in production."
        )

    os.makedirs(app.instance_path, exist_ok=True)

    # Most production deployments (PaaS platforms, nginx, etc.) sit behind a
    # reverse proxy that terminates HTTPS and forwards plain HTTP. Without
    # this, Flask sees every request as HTTP, so Talisman's HTTPS redirect
    # below would redirect-loop. Disable with BEHIND_PROXY=false if the app
    # is exposed directly (e.g. gunicorn handling TLS itself).
    if IS_PRODUCTION and os.environ.get("BEHIND_PROXY", "true").lower() == "true":
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)
    limiter.init_app(app)

    Talisman(
        app,
        force_https=IS_PRODUCTION,
        strict_transport_security=IS_PRODUCTION,
        session_cookie_secure=IS_PRODUCTION,
        content_security_policy={
            "default-src": "'self'",
            "img-src": "'self' data:",
            "style-src": "'self'",
            "script-src": "'self'",
        },
    )

    login_manager.login_view = "pages.login"

    from .models import User

    @login_manager.user_loader
    def load_user(user_id):
        return db.session.get(User, int(user_id))

    @login_manager.unauthorized_handler
    def unauthorized():
        if request.path.startswith("/api/"):
            return jsonify(error="Authentication required."), 401
        return redirect(url_for("pages.login"))

    from .routes.account import bp as account_bp
    from .routes.auth import bp as auth_bp
    from .routes.funds import bp as funds_bp
    from .routes.pages import bp as pages_bp

    app.register_blueprint(pages_bp)
    app.register_blueprint(auth_bp, url_prefix="/api/auth")
    app.register_blueprint(funds_bp, url_prefix="/api/funds")
    app.register_blueprint(account_bp, url_prefix="/api/account")

    @app.context_processor
    def inject_globals():
        return {"current_year": datetime.utcnow().year}

    @app.errorhandler(404)
    def not_found(_err):
        if request.path.startswith("/api/"):
            return jsonify(error="Not found."), 404
        from flask import render_template

        return render_template("404.html"), 404

    @app.errorhandler(429)
    def rate_limited(err):
        message = "Too many requests. Please wait a moment and try again."
        if request.path.startswith("/api/"):
            return jsonify(error=message), 429
        return message, 429

    with app.app_context():
        db.create_all()

    return app
