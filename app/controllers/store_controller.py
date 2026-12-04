from flask import Blueprint, render_template, request, redirect, url_for, session, flash, current_app
from app.database import DatabaseConnection
from app.middlewares.auth_middleware import login_required, role_required
from app.models.store_model import Store
from app.models.channel_connection_model import ChannelConnection
from app.utils.upload import salvar_logo_loja, remover_imagem_produto

store_bp = Blueprint("store", __name__, url_prefix="/store")

ROTULOS_CANAIS = (
    ("aliexpress_seller_id", "Seller ID do AliExpress"),
    ("amazon_seller_id", "Merchant Token da Amazon"),
    ("ml_user_id", "User ID do Mercado Livre"),
    ("shein_seller_id", "Supplier ID da Shein"),
    ("shopee_shop_id", "Shop ID da Shopee"),
    ("tiktok_shop_id", "Shop Code do TikTok Shop"),
)


@store_bp.route("/settings", methods=["GET", "POST"])
@login_required
@role_required(["owner"])
def settings():
    store_id = session.get("store_id")
    store = Store.buscar_por_id(store_id)
    conn_map = {c.channel: c for c in ChannelConnection.listar_por_loja(store_id)} if store_id else {}

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        document = request.form.get("document", "").strip()
        phone = request.form.get("phone", "").strip()
        address = request.form.get("address", "").strip()

        canais = {
            coluna: request.form.get(coluna, "").strip()
            for coluna, _ in ROTULOS_CANAIS
        }
        form_data = {
            "name": name,
            "document": document,
            "phone": phone,
            "address": address,
            **canais,
        }

        if not name:
            flash("O nome da loja é obrigatório.", "danger")
            return render_template("store/settings.html", store=store, conn_map=conn_map, form_data=form_data)

        doc_digits = "".join(ch for ch in document if ch.isdigit())
        if document and len(doc_digits) not in (11, 14):
            flash("Informe um CPF (11 dígitos) ou CNPJ (14 dígitos) válido.", "danger")
            return render_template("store/settings.html", store=store, conn_map=conn_map, form_data=form_data)

        phone_digits = "".join(ch for ch in phone if ch.isdigit())
        if phone and len(phone_digits) not in (10, 11):
            flash("Informe um telefone/WhatsApp válido com DDD (10 ou 11 dígitos).", "danger")
            return render_template("store/settings.html", store=store, conn_map=conn_map, form_data=form_data)

        # Valida unicidade multi-tenant dos identificadores de marketplace entre lojas
        for coluna, rotulo in ROTULOS_CANAIS:
            valor = canais[coluna]
            if valor and Store.canal_id_em_uso(coluna, valor, exclude_store_id=store_id):
                flash(
                    f"O {rotulo} '{valor}' já está vinculado a outra loja cadastrada na plataforma.",
                    "danger",
                )
                return render_template("store/settings.html", store=store, conn_map=conn_map, form_data=form_data)

        logo_file = request.files.get("logo")
        logo_url = store.logo_url if store else None
        logo_antigo_para_remover = None
        novo_logo_salvo = None

        if logo_file and logo_file.filename != "":
            try:
                novo_logo_salvo = salvar_logo_loja(logo_file)
                if novo_logo_salvo:
                    if store and store.logo_url:
                        logo_antigo_para_remover = store.logo_url
                    logo_url = novo_logo_salvo
            except ValueError as ve:
                flash(str(ve), "danger")
                return render_template("store/settings.html", store=store, conn_map=conn_map, form_data=form_data)

        try:
            with DatabaseConnection(immediate=True) as conn:
                cursor = conn.cursor()
                loja_alvo = Store(
                    id=store.id if store else None,
                    name=name,
                    document=document,
                    phone=phone,
                    address=address,
                    logo_url=logo_url,
                    webhook_secret=store.webhook_secret if store else None,
                    created_at=store.created_at if store else None,
                    **canais,
                ).salvar(cursor=cursor)

                ChannelConnection.sincronizar_da_loja(
                    store_id=loja_alvo.id,
                    canais_por_coluna=canais,
                    cursor=cursor,
                )
            store = loja_alvo

            if logo_antigo_para_remover:
                remover_imagem_produto(logo_antigo_para_remover)

            session["store_name"] = store.name
            session["store_logo_url"] = store.logo_url if store.logo_url else None

            flash("Configurações da loja salvas e sincronizadas com as integrações!", "success")
            return redirect(url_for("store.settings"))
        except Exception:
            if novo_logo_salvo:
                remover_imagem_produto(novo_logo_salvo)
            current_app.logger.exception("Erro interno ao salvar configurações da loja.")
            flash("Não foi possível salvar as configurações da loja no momento.", "danger")
            return render_template("store/settings.html", store=store, conn_map=conn_map, form_data=form_data)

    return render_template("store/settings.html", store=store, conn_map=conn_map)


@store_bp.route("/settings/regenerate-webhook-secret", methods=["POST"])
@login_required
@role_required(["owner"])
def regenerate_webhook_secret():
    store_id = session.get("store_id")
    Store.regenerar_webhook_secret(store_id)
    flash(
        "Nova chave secreta de Webhook gerada com sucesso! Atualize o cabeçalho 'X-Webhook-Secret' nos seus canais.",
        "success",
    )
    return redirect(url_for("store.settings"))
