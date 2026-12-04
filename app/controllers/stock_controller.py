import math
from flask import Blueprint, render_template, request, redirect, url_for, session, flash
from app.middlewares.auth_middleware import login_required, role_required
from app.models.variant_model import ProductVariant, StockConflictError
from app.models.stock_movement_model import StockMovement
from app.utils.helpers import parse_inteiro_estrito, url_segura_local

stock_bp = Blueprint("stock", __name__, url_prefix="/stock")


@stock_bp.route("/variant/<int:variant_id>/stock", methods=["POST"])
@login_required
def update_stock(variant_id):
    store_id = session.get("store_id")
    user_id = session.get("user_id")
    destino = url_segura_local(request.referrer, url_for("product.list_products"))

    try:
        new_stock = parse_inteiro_estrito(
            request.form.get("stock_quantity"),
            nome_campo="estoque",
            permitir_zero=True,
        )
        raw_expected = request.form.get("expected_stock")
        expected_stock = None
        if raw_expected is not None and str(raw_expected).strip() != "":
            expected_stock = parse_inteiro_estrito(
                raw_expected,
                nome_campo="estoque anterior",
                permitir_zero=True,
            )

        raw_reason = request.form.get("reason", "").strip()
        motivo = raw_reason if raw_reason else "Ajuste rápido"
    except ValueError as ve:
        flash(str(ve), "danger")
        return redirect(destino)

    try:
        sucesso = ProductVariant.atualizar_stock(
            variant_id,
            store_id,
            new_stock,
            user_id=user_id,
            motivo=motivo,
            expected_stock=expected_stock,
        )
    except StockConflictError as sce:
        flash(str(sce), "warning")
        return redirect(destino)

    if sucesso:
        flash("Estoque atualizado com sucesso.", "success")
    else:
        flash("Variação não encontrada nesta loja.", "danger")
    return redirect(destino)


@stock_bp.route("/movements")
@login_required
@role_required(["owner", "manager"])
def stock_movements():
    store_id = session.get("store_id")
    busca = request.args.get("q", "").strip()
    tipo = request.args.get("tipo", "").strip()
    pagina = max(1, request.args.get("page", 1, type=int))
    por_pagina = 20

    total_itens = StockMovement.contar_por_loja(store_id, busca=busca, tipo=tipo)
    total_paginas = max(1, math.ceil(total_itens / por_pagina))
    if pagina > total_paginas:
        pagina = total_paginas

    offset = (pagina - 1) * por_pagina
    movements = StockMovement.listar_por_loja(
        store_id,
        busca=busca,
        tipo=tipo,
        limite=por_pagina,
        offset=offset,
    )

    return render_template(
        "products/movements.html",
        movements=movements,
        variant=None,
        pagina=pagina,
        total_paginas=total_paginas,
        total_itens=total_itens,
    )


@stock_bp.route("/variant/<int:variant_id>/history")
@login_required
def variant_history(variant_id):
    store_id = session.get("store_id")
    variant = ProductVariant.buscar_por_id(variant_id, store_id)
    if not variant:
        flash("Variação não encontrada.", "danger")
        return redirect(url_for("product.list_products"))

    pagina = max(1, request.args.get("page", 1, type=int))
    por_pagina = 20

    total_itens = StockMovement.contar_por_variante(variant_id, store_id)
    total_paginas = max(1, math.ceil(total_itens / por_pagina))
    if pagina > total_paginas:
        pagina = total_paginas

    offset = (pagina - 1) * por_pagina
    movements = StockMovement.listar_por_variante(
        variant_id=variant_id,
        store_id=store_id,
        limite=por_pagina,
        offset=offset,
    )

    return render_template(
        "products/movements.html",
        movements=movements,
        variant=variant,
        pagina=pagina,
        total_paginas=total_paginas,
        total_itens=total_itens,
    )


@stock_bp.route("/variant/<int:variant_id>/movement", methods=["POST"])
@login_required
def create_movement(variant_id):
    store_id = session.get("store_id")
    user_id = session.get("user_id")

    variant = ProductVariant.buscar_por_id(variant_id, store_id)
    if not variant:
        flash("Variação não encontrada nesta loja.", "danger")
        return redirect(url_for("product.list_products"))

    tipo = request.form.get("movement_type", "entrada").strip()
    if tipo not in ("entrada", "saida", "ajuste"):
        flash("Tipo de movimentação inválido.", "danger")
        return redirect(url_for("stock.variant_history", variant_id=variant_id))

    raw_reason = request.form.get("reason", "").strip()
    motivos_padrao = {
        "entrada": "Entrada manual",
        "saida": "Saída manual",
        "ajuste": "Ajuste manual",
    }
    motivo = raw_reason if raw_reason else motivos_padrao[tipo]

    try:
        quantidade = parse_inteiro_estrito(
            request.form.get("quantity"),
            nome_campo="quantidade",
            permitir_zero=(tipo == "ajuste"),
        )

        if tipo == "saida" and quantidade > variant.stock_quantity:
            flash(
                f"Saldo insuficiente para saída! A variação possui apenas {variant.stock_quantity} un em estoque, "
                f"mas foi solicitada uma saída de {quantidade} un.",
                "danger",
            )
            return redirect(url_for("stock.variant_history", variant_id=variant_id))

    except ValueError as ve:
        flash(str(ve), "danger")
        return redirect(url_for("stock.variant_history", variant_id=variant_id))

    sucesso = ProductVariant.registrar_movimento(
        variant_id=variant_id,
        store_id=store_id,
        user_id=user_id,
        tipo=tipo,
        quantidade=quantidade,
        motivo=motivo,
    )

    if sucesso:
        flash("Movimentação de estoque registrada com sucesso!", "success")
    else:
        flash("Não foi possível processar a movimentação (verifique o saldo disponível).", "danger")

    return redirect(url_for("stock.variant_history", variant_id=variant_id))
