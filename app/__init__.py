import hmac
import math
import secrets
from flask import Flask, render_template, flash, redirect, request, session, abort
from config import Config
from app.utils.helpers import url_segura_local


def format_currency(value):
    try:
        val = float(value)
        if not math.isfinite(val):
            return "R$ 0,00"
        sinal = "-" if val < 0 else ""
        formatted = f"{abs(val):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        return f"{sinal}R$ {formatted}"
    except (ValueError, TypeError):
        return "R$ 0,00"


def format_datetime(value):
    try:
        if not value:
            return "—"
        s = str(value)
        if len(s) >= 19 and s[4] == "-" and s[7] == "-":
            data, hora = s[:10], s[11:19]
            ano, mes, dia = data.split("-")
            return f"{dia}/{mes}/{ano} {hora}"
        return s
    except Exception:
        return value


def format_date(value):
    try:
        if not value:
            return "—"
        s = str(value)[:10]
        if len(s) == 10 and s[4] == "-" and s[7] == "-":
            ano, mes, dia = s.split("-")
            return f"{dia}/{mes}/{ano}"
        return s
    except Exception:
        return value


def gerar_csrf_token() -> str:
    token = session.get("_csrf_token")
    if not token:
        token = secrets.token_hex(32)
        session["_csrf_token"] = token
    return token


def create_app():
    app = Flask(__name__, template_folder="views", static_folder="static")
    app.config.from_object(Config)

    with app.app_context():
        try:
            from init_db import inicializar_banco
            inicializar_banco()
        except Exception as e:
            print(f"Aviso durante a inicialização automática do banco: {e}")

    app.jinja_env.filters["currency"] = format_currency
    app.jinja_env.filters["datetime_format"] = format_datetime
    app.jinja_env.filters["date_format"] = format_date
    app.jinja_env.globals["csrf_token"] = gerar_csrf_token

    @app.before_request
    def verificar_csrf():
        if not app.config.get("CSRF_ENABLED", False):
            return None
        if request.method not in ("POST", "PUT", "PATCH", "DELETE"):
            return None
        if request.endpoint == "order.receive_webhook":
            return None

        token_sessao = session.get("_csrf_token")
        token_enviado = request.form.get("csrf_token") or request.headers.get("X-CSRF-Token")
        if not token_sessao or not token_enviado or not hmac.compare_digest(str(token_sessao), str(token_enviado)):
            abort(403)
        return None

    @app.after_request
    def aplicar_headers_seguranca(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        return response

    from app.controllers.auth_controller import auth_bp
    from app.controllers.main_controller import main_bp
    from app.controllers.product_controller import product_bp
    from app.controllers.stock_controller import stock_bp
    from app.controllers.profile_controller import profile_bp
    from app.controllers.team_controller import team_bp
    from app.controllers.store_controller import store_bp
    from app.controllers.category_controller import category_bp
    from app.controllers.order_controller import order_bp
    from app.controllers.integration_controller import integration_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(main_bp)
    app.register_blueprint(product_bp)
    app.register_blueprint(stock_bp)
    app.register_blueprint(profile_bp)
    app.register_blueprint(team_bp)
    app.register_blueprint(store_bp)
    app.register_blueprint(category_bp)
    app.register_blueprint(order_bp)
    app.register_blueprint(integration_bp)

    @app.route("/favicon.ico")
    def favicon():
        return "", 204

    @app.errorhandler(403)
    def forbidden(error):
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def page_not_found(error):
        return render_template("errors/404.html"), 404

    @app.errorhandler(413)
    def file_too_large(error):
        flash(
            "O volume total enviado excede o limite máximo permitido de 10MB por requisição (máximo de 2MB por imagem).",
            "danger",
        )
        destino = url_segura_local(request.referrer, "/")
        return redirect(destino)

    return app
