import math
from flask import Blueprint, render_template, request, redirect, url_for, session, flash, current_app
from app.database import DatabaseConnection
from app.middlewares.auth_middleware import login_required, role_required
from app.models.product_model import Product
from app.models.variant_model import ProductVariant
from app.models.stock_movement_model import StockMovement
from app.models.category_model import Category
from app.utils.upload import salvar_imagem_produto, remover_imagem_produto
from app.utils.helpers import converter_numero, parse_inteiro_estrito

product_bp = Blueprint("product", __name__, url_prefix="/products")


def _extrair_grade_variantes(prefixo: str = "") -> list:
    row_ids = request.form.getlist(f"{prefixo}variant_row_id[]")
    v_names = request.form.getlist(f"{prefixo}variant_name[]")
    v_skus = request.form.getlist(f"{prefixo}variant_sku[]")
    v_barcodes = request.form.getlist(f"{prefixo}variant_barcode[]")
    v_costs = request.form.getlist(f"{prefixo}variant_cost[]")
    v_prices = request.form.getlist(f"{prefixo}variant_price[]")
    v_stocks = request.form.getlist(f"{prefixo}variant_stock[]")
    v_min_stocks = request.form.getlist(f"{prefixo}variant_min_stock[]")

    total_linhas = max(len(v_skus), len(v_names), len(v_prices), len(row_ids), 0)
    grade = []
    for i in range(total_linhas):
        grade.append(
            {
                "row_id": row_ids[i] if i < len(row_ids) else f"{prefixo or 'row_'}{i}",
                "name": v_names[i] if i < len(v_names) else "",
                "sku": v_skus[i] if i < len(v_skus) else "",
                "barcode": v_barcodes[i] if i < len(v_barcodes) else "",
                "cost": v_costs[i] if i < len(v_costs) else "0,00",
                "price": v_prices[i] if i < len(v_prices) else "",
                "stock": v_stocks[i] if i < len(v_stocks) else "0",
                "min_stock": v_min_stocks[i] if i < len(v_min_stocks) else "5",
            }
        )
    return grade


@product_bp.route("/")
@login_required
def list_products():
    store_id = session.get("store_id")
    busca = request.args.get("q", "").strip()
    cat_id = request.args.get("category_id", type=int)
    status = request.args.get("status", "").strip()
    pagina = max(1, request.args.get("page", 1, type=int))
    por_pagina = 10

    total_itens = Product.contar_por_loja(store_id, busca=busca, category_id=cat_id, status=status)
    total_paginas = max(1, math.ceil(total_itens / por_pagina))
    if pagina > total_paginas:
        pagina = total_paginas

    offset = (pagina - 1) * por_pagina
    products = Product.listar_por_loja(
        store_id,
        busca=busca,
        category_id=cat_id,
        status=status,
        limite=por_pagina,
        offset=offset,
    )
    categories = Category.listar_por_loja(store_id)

    return render_template(
        "products/list.html",
        products=products,
        categories=categories,
        pagina=pagina,
        total_paginas=total_paginas,
        total_itens=total_itens,
    )


@product_bp.route("/novo", methods=["GET", "POST"])
@login_required
@role_required(["owner", "manager"])
def create_product():
    store_id = session.get("store_id")

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        raw_category_id = request.form.get("category_id")
        category_id = None
        if raw_category_id and raw_category_id.isdigit():
            cat = Category.buscar_por_id(int(raw_category_id), store_id)
            if cat:
                category_id = cat.id

        description = request.form.get("description", "").strip()
        weight_g = converter_numero(request.form.get("weight_g"), float, 0.0)
        length_cm = converter_numero(request.form.get("length_cm"), float, 0.0)
        width_cm = converter_numero(request.form.get("width_cm"), float, 0.0)
        height_cm = converter_numero(request.form.get("height_cm"), float, 0.0)
        is_active = converter_numero(request.form.get("is_active"), int, 1)

        has_variants = request.form.get("has_variants") == "1"
        grid_variants = _extrair_grade_variantes("")

        def _render_erro():
            categories = Category.listar_por_loja(store_id)
            return render_template(
                "products/form.html",
                product=None,
                categories=categories,
                form_data=request.form,
                grid_variants=grid_variants,
            )

        if not name:
            flash("O nome do produto é obrigatório.", "danger")
            return _render_erro()

        variantes = []
        fotos_criadas = []

        try:
            if not has_variants:
                sku = request.form.get("simple_sku", "").strip().upper()
                barcode = request.form.get("simple_barcode", "").strip()
                price = converter_numero(request.form.get("simple_price"), float, 0.0)
                cost_price = converter_numero(request.form.get("simple_cost_price"), float, 0.0)
                stock_quantity = parse_inteiro_estrito(
                    request.form.get("simple_stock", "0"),
                    nome_campo="estoque inicial",
                    permitir_zero=True,
                )
                min_stock = max(
                    1,
                    parse_inteiro_estrito(
                        request.form.get("simple_min_stock", "5"),
                        nome_campo="estoque mínimo",
                        permitir_zero=False,
                    ),
                )

                if not sku:
                    flash("O SKU é obrigatório para o produto simples.", "danger")
                    return _render_erro()

                if price <= 0:
                    flash("O preço de venda deve ser superior a zero.", "danger")
                    return _render_erro()

                if ProductVariant.sku_existe(sku, store_id=store_id):
                    flash(f"O SKU '{sku}' já está cadastrado em outro produto desta loja.", "danger")
                    return _render_erro()

                img_file = request.files.get("simple_image")
                img_url = None
                if img_file and img_file.filename != "":
                    img_url = salvar_imagem_produto(img_file, prefixo="var")
                    if img_url:
                        fotos_criadas.append(img_url)

                variantes.append(
                    ProductVariant(
                        product_id=None,
                        sku=sku,
                        barcode=barcode or None,
                        variant_name="Padrão",
                        cost_price=cost_price,
                        price=price,
                        stock_quantity=stock_quantity,
                        min_stock=min_stock,
                        image_url=img_url,
                    )
                )
            else:
                skus_vistos = set()
                for linha in grid_variants:
                    sku = linha["sku"].strip().upper()
                    v_name_raw = linha["name"].strip()
                    v_price_raw = linha["price"].strip()

                    if not sku:
                        if v_name_raw or v_price_raw:
                            flash(
                                f"Informe o SKU da variação '{v_name_raw or 'sem nome'}' antes de salvar.",
                                "danger",
                            )
                            for fc in fotos_criadas:
                                remover_imagem_produto(fc)
                            return _render_erro()
                        continue

                    if sku in skus_vistos:
                        flash(f"SKU duplicado na lista de variações: {sku}", "danger")
                        for fc in fotos_criadas:
                            remover_imagem_produto(fc)
                        return _render_erro()
                    skus_vistos.add(sku)

                    if ProductVariant.sku_existe(sku, store_id=store_id):
                        flash(f"O SKU '{sku}' já está cadastrado em outro produto desta loja.", "danger")
                        for fc in fotos_criadas:
                            remover_imagem_produto(fc)
                        return _render_erro()

                    v_price = converter_numero(v_price_raw, float, 0.0)
                    if v_price <= 0:
                        flash(f"O preço de venda da variação '{sku}' deve ser superior a zero.", "danger")
                        for fc in fotos_criadas:
                            remover_imagem_produto(fc)
                        return _render_erro()

                    v_name = v_name_raw or "Variação"
                    v_barcode = linha["barcode"].strip()
                    v_cost = converter_numero(linha["cost"], float, 0.0)
                    v_stock = parse_inteiro_estrito(
                        linha["stock"] or "0",
                        nome_campo=f"estoque da variação '{sku}'",
                        permitir_zero=True,
                    )
                    v_min = max(
                        1,
                        parse_inteiro_estrito(
                            linha["min_stock"] or "5",
                            nome_campo=f"estoque mínimo da variação '{sku}'",
                            permitir_zero=False,
                        ),
                    )

                    img_file = request.files.get(f"variant_image_{linha['row_id']}")
                    img_url = None
                    if img_file and img_file.filename != "":
                        img_url = salvar_imagem_produto(img_file, prefixo="var")
                        if img_url:
                            fotos_criadas.append(img_url)

                    variantes.append(
                        ProductVariant(
                            product_id=None,
                            sku=sku,
                            barcode=v_barcode or None,
                            variant_name=v_name,
                            cost_price=v_cost,
                            price=v_price,
                            stock_quantity=v_stock,
                            min_stock=v_min,
                            image_url=img_url,
                        )
                    )

                if len(variantes) == 0:
                    flash("Adicione pelo menos uma variação válida com SKU preenchido.", "danger")
                    return _render_erro()

        except ValueError as ve:
            for fc in fotos_criadas:
                remover_imagem_produto(fc)
            flash(str(ve), "danger")
            return _render_erro()

        try:
            user_id = session.get("user_id")
            with DatabaseConnection(immediate=True) as conn:
                cursor = conn.cursor()
                produto = Product(
                    store_id=store_id,
                    category_id=category_id,
                    name=name,
                    description=description,
                    weight_g=weight_g,
                    length_cm=length_cm,
                    width_cm=width_cm,
                    height_cm=height_cm,
                    is_active=is_active,
                    variants=variantes,
                )
                produto.salvar(cursor=cursor)

                for v in produto.variants:
                    if v.stock_quantity > 0:
                        StockMovement(
                            variant_id=v.id,
                            user_id=user_id,
                            movement_type="entrada",
                            quantity=v.stock_quantity,
                            previous_stock=0,
                            resulting_stock=v.stock_quantity,
                            reason="Estoque inicial no cadastro",
                        ).salvar(cursor=cursor)

            flash(f"Produto '{name}' cadastrado com sucesso!", "success")
            return redirect(url_for("product.list_products"))
        except Exception:
            for fc in fotos_criadas:
                remover_imagem_produto(fc)
            current_app.logger.exception("Erro interno ao cadastrar produto.")
            flash("Não foi possível cadastrar o produto no momento. Tente novamente.", "danger")
            return _render_erro()

    categories = Category.listar_por_loja(store_id)
    return render_template("products/form.html", product=None, categories=categories)


@product_bp.route("/<int:product_id>/editar", methods=["GET", "POST"])
@login_required
@role_required(["owner", "manager"])
def edit_product(product_id):
    store_id = session.get("store_id")
    produto = Product.buscar_por_id(product_id, store_id)

    if not produto:
        flash("Produto não encontrado.", "danger")
        return redirect(url_for("product.list_products"))

    if request.method == "POST":
        user_id = session.get("user_id")
        new_grid_variants = _extrair_grade_variantes("new_")

        def _render_erro_edicao():
            categories = Category.listar_por_loja(store_id)
            return render_template(
                "products/form.html",
                product=produto,
                categories=categories,
                form_data=request.form,
                new_grid_variants=new_grid_variants,
            )

        nome_editado = request.form.get("name", "").strip()
        if not nome_editado:
            flash("O nome do produto não pode ficar em branco.", "danger")
            return _render_erro_edicao()

        produto.name = nome_editado

        raw_cat = request.form.get("category_id")
        produto.category_id = None
        if raw_cat and raw_cat.isdigit():
            cat = Category.buscar_por_id(int(raw_cat), store_id)
            if cat:
                produto.category_id = cat.id

        was_active = int(produto.is_active or 0)
        old_prices = {v.id: round(float(v.price or 0.0), 2) for v in produto.variants}
        old_images = {v.id: v.image_url for v in produto.variants}

        produto.description = request.form.get("description", "").strip()
        produto.weight_g = converter_numero(request.form.get("weight_g"), float, 0.0)
        produto.length_cm = converter_numero(request.form.get("length_cm"), float, 0.0)
        produto.width_cm = converter_numero(request.form.get("width_cm"), float, 0.0)
        produto.height_cm = converter_numero(request.form.get("height_cm"), float, 0.0)
        produto.is_active = 1 if request.form.get("is_active") in ("1", 1, True) else 0

        # Exclui os IDs das variações deste próprio anúncio da busca externa (permite swap de SKUs)
        ids_proprias = [pv.id for pv in produto.variants if pv.id is not None]
        todos_skus = set()

        for v in produto.variants:
            v_id = str(v.id)
            v_name = request.form.get(f"v_name_{v_id}", "").strip()
            if not v_name:
                flash(f"O nome da variação (SKU: {v.sku}) não pode ficar em branco.", "danger")
                return _render_erro_edicao()

            novo_sku = request.form.get(f"v_sku_{v_id}", v.sku).strip().upper()
            if not novo_sku:
                flash("O SKU de todas as variações deve ser preenchido.", "danger")
                return _render_erro_edicao()
            if novo_sku in todos_skus:
                flash(f"SKU repetido no formulário de edição: '{novo_sku}'.", "danger")
                return _render_erro_edicao()
            todos_skus.add(novo_sku)

            if ProductVariant.sku_existe(novo_sku, store_id=store_id, exclude_variant_ids=ids_proprias):
                flash(f"O SKU '{novo_sku}' já está cadastrado em outro produto da loja.", "danger")
                return _render_erro_edicao()

            v_price = converter_numero(request.form.get(f"v_price_{v_id}"), float, 0.0)
            if v_price <= 0:
                flash(f"O preço de venda da variação '{novo_sku}' deve ser superior a zero.", "danger")
                return _render_erro_edicao()

        novas_linhas_validas = []
        for linha in new_grid_variants:
            n_sku = linha["sku"].strip().upper()
            n_name_raw = linha["name"].strip()
            n_price_raw = linha["price"].strip()

            if not n_sku:
                if n_name_raw or n_price_raw:
                    flash(
                        f"Informe o SKU da nova variação '{n_name_raw or 'sem nome'}' ou remova a linha vazia.",
                        "danger",
                    )
                    return _render_erro_edicao()
                continue

            if n_sku in todos_skus:
                flash(f"O SKU '{n_sku}' de uma nova variação conflita com outra variação deste anúncio.", "danger")
                return _render_erro_edicao()
            todos_skus.add(n_sku)

            if ProductVariant.sku_existe(n_sku, store_id=store_id, exclude_variant_ids=ids_proprias):
                flash(f"O SKU '{n_sku}' da nova variação já pertence a outro produto da loja.", "danger")
                return _render_erro_edicao()

            n_price = converter_numero(n_price_raw, float, 0.0)
            if n_price <= 0:
                flash(f"O preço de venda da nova variação '{n_sku}' deve ser superior a zero.", "danger")
                return _render_erro_edicao()

            novas_linhas_validas.append(linha)

        total_previsto = len(produto.variants) + len(novas_linhas_validas)
        if total_previsto == 0:
            flash("O anúncio deve conter pelo menos uma variação válida preenchida.", "danger")
            return _render_erro_edicao()

        fotos_novas_criadas = []
        fotos_antigas_para_remover = []
        ajustes_estoque_solicitados = {}

        try:
            for v in produto.variants:
                v_id = str(v.id)
                v.variant_name = request.form.get(f"v_name_{v_id}", v.variant_name).strip()
                v.sku = request.form.get(f"v_sku_{v_id}", v.sku).strip().upper()
                v.barcode = request.form.get(f"v_barcode_{v_id}", "").strip() or None
                v.cost_price = converter_numero(request.form.get(f"v_cost_{v_id}"), float, v.cost_price)
                v.price = converter_numero(request.form.get(f"v_price_{v_id}"), float, v.price)
                v.min_stock = max(
                    1,
                    parse_inteiro_estrito(
                        request.form.get(f"v_min_{v_id}", str(v.min_stock)),
                        nome_campo=f"estoque mínimo ({v.sku})",
                        permitir_zero=False,
                    ),
                )

                novo_stock = parse_inteiro_estrito(
                    request.form.get(f"v_stock_{v_id}", str(v.stock_quantity)),
                    nome_campo=f"estoque ({v.sku})",
                    permitir_zero=True,
                )
                raw_orig = request.form.get(f"v_stock_orig_{v_id}")
                orig_stock = (
                    parse_inteiro_estrito(raw_orig, nome_campo=f"estoque original ({v.sku})", permitir_zero=True)
                    if raw_orig is not None and str(raw_orig).strip() != ""
                    else None
                )

                # Só altera estoque se o usuário realmente modificou o campo na tela (evita sobrescrever vendas por webhook)
                if orig_stock is None:
                    if novo_stock != v.stock_quantity:
                        ajustes_estoque_solicitados[v.id] = (novo_stock, None)
                elif novo_stock != orig_stock:
                    ajustes_estoque_solicitados[v.id] = (novo_stock, orig_stock)

                remover_foto = request.form.get(f"v_remove_image_{v_id}") == "1"
                img_file = request.files.get(f"v_image_{v_id}")

                if img_file and img_file.filename != "":
                    nova_img = salvar_imagem_produto(img_file, prefixo="var")
                    if nova_img:
                        fotos_novas_criadas.append(nova_img)
                        if v.image_url:
                            fotos_antigas_para_remover.append(v.image_url)
                        v.image_url = nova_img
                elif remover_foto and v.image_url:
                    fotos_antigas_para_remover.append(v.image_url)
                    v.image_url = None

            novas_variantes_pendentes = []
            for linha in novas_linhas_validas:
                n_sku = linha["sku"].strip().upper()
                n_name = linha["name"].strip() or "Variação"
                n_barcode = linha["barcode"].strip()
                n_cost = converter_numero(linha["cost"], float, 0.0)
                n_price = converter_numero(linha["price"], float, 0.0)
                n_stock = parse_inteiro_estrito(
                    linha["stock"] or "0",
                    nome_campo=f"estoque inicial ({n_sku})",
                    permitir_zero=True,
                )
                n_min = max(
                    1,
                    parse_inteiro_estrito(
                        linha["min_stock"] or "5",
                        nome_campo=f"estoque mínimo ({n_sku})",
                        permitir_zero=False,
                    ),
                )

                n_img_file = request.files.get(f"new_variant_image_{linha['row_id']}")
                n_img = None
                if n_img_file and n_img_file.filename != "":
                    n_img = salvar_imagem_produto(n_img_file, prefixo="var")
                    if n_img:
                        fotos_novas_criadas.append(n_img)

                novas_variantes_pendentes.append(
                    ProductVariant(
                        product_id=produto.id,
                        sku=n_sku,
                        barcode=n_barcode or None,
                        variant_name=n_name,
                        cost_price=n_cost,
                        price=n_price,
                        stock_quantity=n_stock,
                        min_stock=n_min,
                        image_url=n_img,
                    )
                )
        except ValueError as ve:
            for fn in fotos_novas_criadas:
                remover_imagem_produto(fn)
            flash(str(ve), "danger")
            return _render_erro_edicao()

        try:
            with DatabaseConnection(immediate=True) as conn:
                cursor = conn.cursor()

                # Verifica saldo real dentro da transação BEGIN IMMEDIATE antes de salvar
                movimentacoes_pendentes = []
                for v in produto.variants:
                    cursor.execute("SELECT stock_quantity FROM product_variants WHERE id = ?", (v.id,))
                    live_row = cursor.fetchone()
                    live_stock = int(live_row["stock_quantity"]) if live_row else v.stock_quantity

                    if v.id in ajustes_estoque_solicitados:
                        novo_stock, orig_stock = ajustes_estoque_solicitados[v.id]
                        if orig_stock is not None and live_stock != orig_stock:
                            raise ValueError(
                                f"O estoque do SKU '{v.sku}' foi alterado concorrentemente para {live_stock} un "
                                f"enquanto você editava o produto. Recarregue a página antes de ajustar o saldo."
                            )
                        if novo_stock != live_stock:
                            diferenca = novo_stock - live_stock
                            v.stock_quantity = novo_stock
                            movimentacoes_pendentes.append(
                                {
                                    "variant": v,
                                    "type": "ajuste",
                                    "qty": abs(diferenca),
                                    "prev": live_stock,
                                    "res": novo_stock,
                                    "reason": "Ajuste na tela de edição do produto",
                                }
                            )
                        else:
                            v.stock_quantity = live_stock
                    else:
                        # Preserva o saldo atualizado em tempo real (ex.: venda por webhook)
                        v.stock_quantity = live_stock

                produto.salvar(cursor=cursor)

                for mov in movimentacoes_pendentes:
                    StockMovement(
                        variant_id=mov["variant"].id,
                        user_id=user_id,
                        movement_type=mov["type"],
                        quantity=mov["qty"],
                        previous_stock=mov["prev"],
                        resulting_stock=mov["res"],
                        reason=mov["reason"],
                    ).salvar(cursor=cursor)

                for nv in novas_variantes_pendentes:
                    nv.salvar(cursor=cursor)
                    produto.variants.append(nv)

                    if nv.stock_quantity > 0:
                        StockMovement(
                            variant_id=nv.id,
                            user_id=user_id,
                            movement_type="entrada",
                            quantity=nv.stock_quantity,
                            previous_stock=0,
                            resulting_stock=nv.stock_quantity,
                            reason="Estoque inicial da nova variação",
                        ).salvar(cursor=cursor)

                # Propaga alterações de status (ativo/inativo), estoque e preço para os canais conectados
                from app.services.sync_engine import SyncEngine
                status_mudou = int(produto.is_active) != was_active
                ids_estoque_alterado = {m["variant"].id for m in movimentacoes_pendentes}

                for v in produto.variants:
                    if not v.id:
                        continue
                    if status_mudou or v.id in ids_estoque_alterado:
                        SyncEngine.enfileirar_propagacao_variante(
                            store_id=store_id,
                            variant_id=v.id,
                            trigger_source="product_status_toggle" if status_mudou else "product_edit_stock",
                            cursor=cursor,
                        )
                    if v.id in old_prices and round(float(v.price or 0.0), 2) != old_prices[v.id]:
                        SyncEngine.enfileirar_propagacao_preco(
                            store_id=store_id,
                            variant_id=v.id,
                            trigger_source="product_edit_price",
                            cursor=cursor,
                        )

            for foto_antiga in fotos_antigas_para_remover:
                remover_imagem_produto(foto_antiga)

            from app.services.sync_engine import SyncEngine
            SyncEngine.disparar_se_auto(store_id)

            flash("Produto atualizado com sucesso!", "success")
            return redirect(url_for("product.list_products"))

        except ValueError as ve:
            for fn in fotos_novas_criadas:
                remover_imagem_produto(fn)
            for v in produto.variants:
                if v.id in old_images:
                    v.image_url = old_images[v.id]
            flash(str(ve), "warning")
            return _render_erro_edicao()
        except Exception:
            for fn in fotos_novas_criadas:
                remover_imagem_produto(fn)
            for v in produto.variants:
                if v.id in old_images:
                    v.image_url = old_images[v.id]
            current_app.logger.exception("Erro interno ao atualizar produto.")
            flash("Não foi possível atualizar o produto no momento. Tente novamente.", "danger")
            return _render_erro_edicao()

    categories = Category.listar_por_loja(store_id)
    return render_template("products/form.html", product=produto, categories=categories)


@product_bp.route("/variant/<int:variant_id>/excluir", methods=["POST"])
@login_required
@role_required(["owner", "manager"])
def delete_variant(variant_id):
    store_id = session.get("store_id")
    variant = ProductVariant.buscar_por_id(variant_id, store_id)

    if not variant:
        flash("Variação não encontrada.", "danger")
        return redirect(url_for("product.list_products"))

    sucesso, mensagem = ProductVariant.excluir_seguro(variant_id, store_id)
    flash(mensagem, "info" if sucesso else "danger")
    return redirect(url_for("product.edit_product", product_id=variant.product_id))


@product_bp.route("/<int:product_id>/excluir", methods=["POST"])
@login_required
@role_required(["owner"])
def delete_product(product_id):
    store_id = session.get("store_id")
    sucesso, mensagem = Product.excluir_seguro(product_id, store_id)
    flash(mensagem, "info" if sucesso else "danger")
    return redirect(url_for("product.list_products"))
