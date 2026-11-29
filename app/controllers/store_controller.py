from flask import Blueprint, render_template, request, redirect, url_for, session, flash, current_app
from app.middlewares.auth_middleware import login_required, role_required
from app.models.store_model import Store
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

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        document = request.form.get("document", "").strip()
        phone = request.form.get("phone", "").strip()
        address = request.form.get("address", "").strip()

        canais = {
            coluna: request.form.get(coluna, "").strip()
            for coluna, _ in ROTULOS_CANAIS
        }

        if not name:
            flash("O nome da loja é obrigatório.", "danger")
            return render_template("store/settings.html", store=store)

        # Valida unicidade multi-tenant dos identificadores de marketplace entre lojas
        for coluna, rotulo in ROTULOS_CANAIS:
            valor = canais[coluna]
            if valor and Store.canal_id_em_uso(coluna, valor, exclude_store_id=store_id):
                flash(
                    f"O {rotulo} '{valor}' já está vinculado a outra loja cadastrada na plataforma.",
                    "danger",
                )
                return render_template("store/settings.html", store=store)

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
                return render_template("store/settings.html", store=store)

        try:
            if store:
                store.name = name
                store.document = document
                store.phone = phone
                store.address = address
                store.shopee_shop_id = canais["shopee_shop_id"]
                store.ml_user_id = canais["ml_user_id"]
                store.tiktok_shop_id = canais["tiktok_shop_id"]
                store.aliexpress_seller_id = canais["aliexpress_seller_id"]
                store.amazon_seller_id = canais["amazon_seller_id"]
                store.shein_seller_id = canais["shein_seller_id"]
                store.logo_url = logo_url
                store.salvar()
            else:
                store = Store(
                    name=name,
                    document=document,
                    phone=phone,
                    address=address,
                    logo_url=logo_url,
                    **canais,
                ).salvar()

            if logo_antigo_para_remover:
                remover_imagem_produto(logo_antigo_para_remover)

            session["store_name"] = store.name
            session["store_logo_url"] = store.logo_url if store.logo_url else None

            flash("Configurações da loja salvas com sucesso!", "success")
            return redirect(url_for("store.settings"))
        except Exception:
            if novo_logo_salvo:
                remover_imagem_produto(novo_logo_salvo)
            current_app.logger.exception("Erro interno ao salvar configurações da loja.")
            flash("Não foi possível salvar as configurações da loja no momento.", "danger")

    return render_template("store/settings.html", store=store)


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
