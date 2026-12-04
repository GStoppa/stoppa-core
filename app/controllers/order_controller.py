import math
from flask import Blueprint, render_template, request, redirect, url_for, session, flash, jsonify, current_app
from app.middlewares.auth_middleware import login_required, role_required
from app.models.store_model import Store
from app.models.order_model import (
    Order,
    VALID_CHANNELS,
    VALID_STATUSES,
    OrderValidationError,
    OrderNotFoundError,
    OrderAuthError,
    InsufficientStockError,
)
from app.utils.helpers import parse_inteiro_estrito, parse_float_finito, url_segura_local, rate_limiter

order_bp = Blueprint("order", __name__, url_prefix="/orders")


@order_bp.route("/")
@login_required
def list_orders():
    store_id = session.get("store_id")
    is_gestor = session.get("user_role") in ("owner", "manager")

    busca = request.args.get("q", "").strip()
    channel = request.args.get("channel", "").strip().lower()
    status = request.args.get("status", "").strip().lower()
    pagina = max(1, request.args.get("page", 1, type=int))
    por_pagina = 15

    total_itens = Order.contar_por_loja(
        store_id=store_id,
        busca=busca or None,
        channel=channel or None,
        status=status or None,
    )
    total_paginas = max(1, math.ceil(total_itens / por_pagina))
    if pagina > total_paginas:
        pagina = total_paginas

    offset = (pagina - 1) * por_pagina
    orders = Order.listar_por_loja(
        store_id=store_id,
        busca=busca or None,
        channel=channel or None,
        status=status or None,
        limite=por_pagina,
        offset=offset,
    )

    metricas = Order.obter_metricas_pedidos(store_id)
    if not is_gestor:
        metricas["receita_confirmada"] = 0.0
        for ch_info in metricas.get("por_canal", {}).values():
            ch_info["total"] = 0.0

    is_owner = session.get("user_role") == "owner"
    variantes = Order.listar_variantes_para_venda(store_id) if is_gestor else []
    store = Store.buscar_por_id(store_id) if is_owner else None

    return render_template(
        "orders/list.html",
        orders=orders,
        metricas=metricas,
        variantes=variantes,
        store=store,
        channels=VALID_CHANNELS,
        statuses=VALID_STATUSES,
        pagina=pagina,
        total_paginas=total_paginas,
        total_itens=total_itens,
    )


@order_bp.route("/simulate", methods=["POST"])
@login_required
@role_required(["owner", "manager"])
def simulate_order():
    store_id = session.get("store_id")
    user_id = session.get("user_id")

    channel = request.form.get("channel", "aliexpress").strip().lower()
    customer_name = request.form.get("customer_name", "").strip()
    customer_document = request.form.get("customer_document", "").strip()
    external_order_id = request.form.get("external_order_id", "").strip()
    status = request.form.get("status", "pago").strip().lower()
    notes = request.form.get("notes", "").strip()

    variant_ids = request.form.getlist("variant_id[]")
    quantities = request.form.getlist("quantity[]")
    unit_prices = request.form.getlist("unit_price[]")

    if not variant_ids and request.form.get("variant_id"):
        variant_ids = [request.form.get("variant_id")]
        quantities = [request.form.get("quantity", "1")]
        unit_prices = [request.form.get("unit_price", "")]

    items_input = []
    try:
        for idx, raw_vid in enumerate(variant_ids):
            if not raw_vid or not str(raw_vid).strip():
                continue

            raw_qty = quantities[idx] if idx < len(quantities) else "1"
            raw_price = unit_prices[idx] if idx < len(unit_prices) else ""

            vid_int = parse_inteiro_estrito(raw_vid, nome_campo=f"variante #{idx + 1}", permitir_zero=False)
            qtd = parse_inteiro_estrito(raw_qty, nome_campo=f"quantidade do item #{idx + 1}", permitir_zero=False)
            item_dict = {"variant_id": vid_int, "quantity": qtd}

            if raw_price is not None and str(raw_price).strip() != "":
                item_dict["unit_price"] = parse_float_finito(
                    raw_price,
                    nome_campo=f"preço unitário do item #{idx + 1}",
                    permitir_zero=True,
                )

            items_input.append(item_dict)
    except ValueError as ve:
        flash(str(ve), "danger")
        return redirect(url_for("order.list_orders"))

    try:
        pedido, criado_agora = Order.criar_pedido_com_baixa(
            store_id=store_id,
            channel=channel,
            customer_name=customer_name,
            items_input=items_input,
            external_order_id=external_order_id or None,
            customer_document=customer_document or None,
            status=status,
            notes=notes or None,
            user_id=user_id,
            origem_label="Simulador Multicanal",
        )

        if criado_agora:
            flash(
                f"Venda #{pedido.external_order_id} ({pedido.channel_label}) aprovada! "
                f"Baixa automática de {pedido.total_units} un aplicada ao estoque físico e auditada.",
                "success",
            )
        else:
            flash(
                f"Idempotência ativa: o pedido #{pedido.external_order_id} ({pedido.channel_label}) "
                f"já estava registrado. Nenhuma baixa duplicada foi executada.",
                "info",
            )

    except InsufficientStockError as e:
        flash(f"Venda bloqueada pela blindagem de estoque: {e}", "danger")
    except (OrderValidationError, OrderNotFoundError) as e:
        flash(str(e), "danger")
    except Exception:
        current_app.logger.exception("Erro inesperado ao processar simulação de pedido.")
        flash("Erro inesperado ao processar a simulação do pedido.", "danger")

    return redirect(url_for("order.list_orders"))


@order_bp.route("/<int:order_id>/status", methods=["POST"])
@login_required
def update_order_status(order_id):
    store_id = session.get("store_id")
    user_id = session.get("user_id")
    user_role = session.get("user_role")
    destino = url_segura_local(request.referrer, url_for("order.list_orders"))

    novo_status = request.form.get("status", "").strip().lower()

    if novo_status == "cancelado" and user_role not in ("owner", "manager"):
        flash(
            "Apenas proprietários ou gerentes têm permissão para cancelar pedidos e estornar estoque.",
            "danger",
        )
        return redirect(destino)

    sucesso, mensagem = Order.atualizar_status(
        order_id=order_id,
        store_id=store_id,
        novo_status=novo_status,
        user_id=user_id,
    )

    flash(mensagem, "success" if sucesso else "danger")
    return redirect(destino)


@order_bp.route("/webhook/<string:channel>", methods=["POST"])
def receive_webhook(channel):
    """
    Endpoint receptor autenticado de Webhooks Multicanal
    (AliExpress, Amazon, Mercado Livre, Shein, Shopee e TikTok Shop).
    Exige cabeçalho 'X-Webhook-Secret' correspondente à loja de destino.
    """
    canal_norm = (channel or "").strip().lower()
    if canal_norm not in VALID_CHANNELS:
        return (
            jsonify(
                {
                    "ok": False,
                    "error": "invalid_channel",
                    "message": f"Canal '{channel}' não é suportado pelo barramento.",
                }
            ),
            400,
        )

    ip_origem = request.remote_addr or "local"
    if not rate_limiter.permitir(f"wh:{ip_origem}:{canal_norm}", limite=60, janela_segundos=60):
        return (
            jsonify(
                {
                    "ok": False,
                    "error": "rate_limited",
                    "message": "Limite de requisições de webhook excedido. Aguarde antes de reenviar.",
                }
            ),
            429,
        )

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return (
            jsonify(
                {
                    "ok": False,
                    "error": "invalid_json",
                    "message": "O corpo da requisição deve ser um objeto JSON válido.",
                }
            ),
            400,
        )

    provided_secret = request.headers.get("X-Webhook-Secret", "")

    try:
        store_id = Order.resolver_loja_webhook(canal_norm, payload, provided_secret=provided_secret)

        from app.models.channel_connection_model import ChannelConnection
        from app.models.sync_job_model import SyncLog
        from app.integrations.registry import get_connector

        conn_obj = ChannelConnection.buscar_por_canal(store_id, canal_norm)
        if conn_obj and conn_obj.status == "disconnected":
            SyncLog.registrar(
                store_id=store_id,
                channel=canal_norm,
                event_type="webhook_in",
                direction="inbound",
                status="skipped",
                message=f"Webhook rejeitado pois o canal {conn_obj.channel_label} está desconectado nas integrações.",
            )
            return (
                jsonify(
                    {
                        "ok": False,
                        "error": "channel_disconnected",
                        "message": f"O canal {conn_obj.channel_label} está desconectado nesta loja.",
                    }
                ),
                403,
            )

        if conn_obj:
            parsed = get_connector(conn_obj).parse_webhook(dict(request.headers), payload)
        else:
            customer_block = payload.get("customer") if isinstance(payload.get("customer"), dict) else {}
            parsed = {
                "customer_name": payload.get("customer_name") or customer_block.get("name") or "Cliente Marketplace",
                "customer_document": payload.get("customer_document") or customer_block.get("document") or None,
                "external_order_id": payload.get("external_order_id") or payload.get("order_id") or payload.get("order_sn"),
                "status": payload.get("status") or "pago",
                "notes": payload.get("notes") or None,
                "items": payload.get("items") or [],
            }

        customer_name = parsed.get("customer_name") or "Cliente Marketplace"
        customer_document = parsed.get("customer_document")
        external_order_id = parsed.get("external_order_id")
        status = parsed.get("status") or "pago"
        notes = parsed.get("notes")
        items_input = parsed.get("items") or []

        pedido, criado_agora = Order.criar_pedido_com_baixa(
            store_id=store_id,
            channel=channel,
            customer_name=customer_name,
            items_input=items_input,
            external_order_id=str(external_order_id) if external_order_id is not None else None,
            customer_document=str(customer_document) if customer_document is not None else None,
            status=str(status),
            notes=str(notes) if notes is not None else None,
            user_id=None,
            origem_label="Webhook API",
        )

        SyncLog.registrar(
            store_id=store_id,
            channel=channel,
            event_type="webhook_in",
            direction="inbound",
            status="success" if criado_agora else "skipped",
            message=(
                f"Pedido #{pedido.external_order_id} recebido via webhook e estoque abatido."
                if criado_agora
                else f"Webhook duplicado ignorado por idempotência (#{pedido.external_order_id})."
            ),
            payload_summary=f"order={pedido.external_order_id} items={len(pedido.items)}",
        )

        if criado_agora:
            return (
                jsonify(
                    {
                        "ok": True,
                        "idempotent": False,
                        "message": "Venda sincronizada e saldo físico abatido com sucesso.",
                        "order": pedido.to_dict(),
                    }
                ),
                201,
            )

        return (
            jsonify(
                {
                    "ok": True,
                    "idempotent": True,
                    "message": "Evento de venda já processado anteriormente. Estoque preservado.",
                    "order": pedido.to_dict(),
                }
            ),
            200,
        )

    except OrderAuthError as e:
        return jsonify({"ok": False, "error": "unauthorized", "message": str(e)}), 401
    except OrderValidationError as e:
        return jsonify({"ok": False, "error": "validation_error", "message": str(e)}), 400
    except OrderNotFoundError as e:
        return jsonify({"ok": False, "error": "not_found", "message": str(e)}), 404
    except InsufficientStockError as e:
        return (
            jsonify(
                {
                    "ok": False,
                    "error": "insufficient_stock",
                    "message": str(e),
                    "sku": e.sku,
                    "available": e.available,
                    "requested": e.requested,
                }
            ),
            409,
        )
    except Exception:
        current_app.logger.exception("Falha interna ao processar webhook de pedido.")
        return (
            jsonify(
                {
                    "ok": False,
                    "error": "internal_error",
                    "message": "Falha interna ao processar o webhook de pedido.",
                }
            ),
            500,
        )
