from flask import Blueprint, render_template, session, redirect, url_for, request, jsonify
from app.middlewares.auth_middleware import login_required
from app.models.product_model import Product
from app.models.channel_connection_model import ORDERED_CHANNELS
from app.services.analytics_service import AnalyticsService

main_bp = Blueprint("main", __name__)


@main_bp.route("/")
def landing():
    if "user_id" in session:
        return redirect(url_for("main.welcome"))
    return render_template("main/landing.html")


@main_bp.route("/landing")
def landing_preview():
    return render_template("main/landing.html")


@main_bp.route("/welcome")
@login_required
def welcome():
    store_id = session.get("store_id")
    is_gestor = session.get("user_role") in ("owner", "manager")

    days = request.args.get("days", 30, type=int)
    channel = request.args.get("channel", "all")

    analytics = AnalyticsService.obter_painel_completo(
        store_id=store_id,
        days=days,
        channel=channel,
        is_gestor=is_gestor,
    )
    metricas = analytics["summary"]
    produtos_criticos = Product.listar_produtos_criticos(store_id, limite=8)

    margem_geral = metricas["margem_geral"]
    margem_negativa = is_gestor and metricas["valor_estoque"] > 0 and margem_geral <= 0
    estoque_100_em_dia = metricas["baixo_estoque"] == 0 and metricas["esgotados"] == 0

    return render_template(
        "main/welcome.html",
        metricas=metricas,
        analytics=analytics,
        ordered_channels=ORDERED_CHANNELS,
        produtos_criticos=produtos_criticos,
        margem_geral=margem_geral,
        margem_negativa=margem_negativa,
        estoque_100_em_dia=estoque_100_em_dia,
    )


@main_bp.route("/api/dashboard/metrics")
@login_required
def dashboard_metrics_api():
    store_id = session.get("store_id")
    is_gestor = session.get("user_role") in ("owner", "manager")

    days = request.args.get("days", 30, type=int)
    channel = request.args.get("channel", "all")

    analytics = AnalyticsService.obter_painel_completo(
        store_id=store_id,
        days=days,
        channel=channel,
        is_gestor=is_gestor,
    )
    return jsonify({"ok": True, "data": analytics})


@main_bp.route("/dashboard")
@login_required
def dashboard():
    return redirect(url_for("main.welcome"))
