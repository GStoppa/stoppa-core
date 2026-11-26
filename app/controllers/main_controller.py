from flask import Blueprint, render_template, session, redirect, url_for
from app.middlewares.auth_middleware import login_required
from app.models.product_model import Product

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

    metricas = Product.obter_metricas_dashboard(store_id)
    produtos_criticos = Product.listar_produtos_criticos(store_id)

    margem_geral = 0.0
    if metricas["valor_estoque"] > 0:
        margem_geral = round(
            ((metricas["valor_estoque"] - metricas["custo_estoque"]) / metricas["valor_estoque"]) * 100,
            2,
        )

    # Loja sem patrimônio não deve acionar alerta de prejuízo
    margem_negativa = metricas["valor_estoque"] > 0 and margem_geral <= 0
    estoque_100_em_dia = metricas["baixo_estoque"] == 0 and metricas["esgotados"] == 0

    # Defesa em profundidade RBAC: remove métricas financeiras sensíveis do contexto do operador
    if not is_gestor:
        metricas["valor_estoque"] = 0.0
        metricas["custo_estoque"] = 0.0
        metricas["lucro_projetado"] = 0.0
        margem_geral = 0.0
        margem_negativa = False

    return render_template(
        "main/welcome.html",
        metricas=metricas,
        produtos_criticos=produtos_criticos,
        margem_geral=margem_geral,
        margem_negativa=margem_negativa,
        estoque_100_em_dia=estoque_100_em_dia,
    )


@main_bp.route("/dashboard")
@login_required
def dashboard():
    return redirect(url_for("main.welcome"))
