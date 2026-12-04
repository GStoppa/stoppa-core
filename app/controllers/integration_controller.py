from flask import (
    Blueprint,
    render_template,
    request,
    redirect,
    url_for,
    session,
    flash,
    jsonify,
)
from app.middlewares.auth_middleware import login_required, role_required
from app.models.store_model import Store
from app.models.channel_connection_model import (
    ChannelConnection,
    ORDERED_CHANNELS,
    VALID_CHANNEL_MAP,
)
from app.models.channel_listing_model import ChannelListing
from app.models.sync_job_model import SyncJob, SyncLog
from app.models.order_model import Order, InsufficientStockError, OrderValidationError, OrderNotFoundError
from app.services.sync_engine import SyncEngine
from app.utils.helpers import parse_inteiro_estrito, parse_float_finito

integration_bp = Blueprint("integration", __name__, url_prefix="/integrations")


def _wants_json() -> bool:
    accept = request.headers.get("Accept", "")
    return "application/json" in accept or request.headers.get("X-Requested-With") == "fetch"


@integration_bp.route("/")
@login_required
@role_required(["owner", "manager"])
def index():
    store_id = session.get("store_id")
    connections = ChannelConnection.listar_por_loja(store_id)
    resumo_canais = ChannelListing.resumo_por_canal(store_id)
    metricas_fila = SyncJob.obter_metricas(store_id)
    store = Store.buscar_por_id(store_id)

    total_conectados = sum(1 for c in connections if c.status == "connected")
    total_skus_vinculados = sum(v["total"] for v in resumo_canais.values())
    total_divergencias = sum(v["drifted"] for v in resumo_canais.values())

    return render_template(
        "integrations/index.html",
        connections=connections,
        resumo_canais=resumo_canais,
        metricas_fila=metricas_fila,
        store=store,
        ordered_channels=ORDERED_CHANNELS,
        total_conectados=total_conectados,
        total_skus_vinculados=total_skus_vinculados,
        total_divergencias=total_divergencias,
    )


@integration_bp.route("/channel/<channel>/save", methods=["POST"])
@login_required
@role_required(["owner", "manager"])
def save_channel(channel):
    store_id = session.get("store_id")
    canal = (channel or "").strip().lower()
    if canal not in VALID_CHANNEL_MAP:
        flash("Canal de marketplace inválido.", "danger")
        return redirect(url_for("integration.index"))

    mode = request.form.get("mode", "sandbox").strip().lower()
    seller_external_id = request.form.get("seller_external_id", "").strip()
    access_token = request.form.get("access_token", "").strip()
    refresh_token = request.form.get("refresh_token", "").strip()
    api_secret = request.form.get("api_secret", "").strip()
    auto_sync_stock = request.form.get("auto_sync_stock") == "1"
    connect_now = request.form.get("connect_status", "connected").strip().lower()

    try:
        fail_rate_pct = float(request.form.get("sandbox_fail_rate_pct") or 0.0)
    except ValueError:
        fail_rate_pct = 0.0
    try:
        latency_ms = int(request.form.get("sandbox_latency_ms") or 45)
    except ValueError:
        latency_ms = 45

    status_alvo = "disconnected" if connect_now == "disconnected" else "connected"
    is_owner = session.get("user_role") == "owner"

    if not is_owner and (access_token or refresh_token or api_secret):
        flash("Apenas o Proprietário pode cadastrar ou substituir tokens e segredos de API.", "warning")

    try:
        conn_saved = ChannelConnection.salvar_configuracao(
            store_id=store_id,
            channel=canal,
            mode=mode,
            status=status_alvo,
            seller_external_id=seller_external_id,
            access_token=access_token or None,
            refresh_token=refresh_token or None,
            api_secret=api_secret or None,
            auto_sync_stock=auto_sync_stock,
            sandbox_fail_rate=max(0.0, min(1.0, fail_rate_pct / 100.0)),
            sandbox_latency_ms=latency_ms,
            allow_credentials=is_owner,
        )
    except ValueError as ve:
        flash(str(ve), "danger")
        return redirect(url_for("integration.index"))

    if status_alvo == "connected":
        res = SyncEngine.testar_conexao_canal(store_id, canal)
        if res.ok:
            flash(f"{conn_saved.channel_label}: configuração salva e conexão validada ({res.latency_ms} ms).", "success")
        else:
            flash(f"{conn_saved.channel_label}: configuração salva, mas o teste falhou — {res.message}", "warning")
    else:
        flash(f"{conn_saved.channel_label}: canal desconectado com segurança.", "info")

    return redirect(url_for("integration.index"))


@integration_bp.route("/channel/<channel>/test", methods=["POST"])
@login_required
@role_required(["owner", "manager"])
def test_channel(channel):
    store_id = session.get("store_id")
    canal = (channel or "").strip().lower()
    if canal not in VALID_CHANNEL_MAP:
        if _wants_json():
            return jsonify({"ok": False, "message": "Canal inválido."}), 400
        flash("Canal inválido.", "danger")
        return redirect(url_for("integration.index"))

    res = SyncEngine.testar_conexao_canal(store_id, canal)
    conn_after = ChannelConnection.buscar_por_canal(store_id, canal)

    if _wants_json():
        return jsonify(
            {
                "ok": res.ok,
                "channel": canal,
                "status": conn_after.status if conn_after else "error",
                "latency_ms": res.latency_ms,
                "message": res.message,
            }
        ), (200 if res.ok else 422)

    flash(res.message, "success" if res.ok else "danger")
    return redirect(url_for("integration.index"))


@integration_bp.route("/reconcile", methods=["POST"])
@login_required
@role_required(["owner", "manager"])
def reconcile():
    store_id = session.get("store_id")
    canal = request.form.get("channel", "").strip().lower() or None
    auto_fix = request.form.get("auto_fix") == "1"
    origem = request.form.get("redirect_to", "index")

    rel = SyncEngine.reconciliar_divergencias(
        store_id=store_id,
        channel=canal,
        auto_corrigir=auto_fix,
    )

    if _wants_json():
        return jsonify({"ok": True, **rel})

    if rel["checked"] == 0:
        flash("Nenhum anúncio ativo em canal conectado para reconciliar no momento.", "info")
    elif rel["drifts_found"] == 0:
        flash(
            f"Reconciliação concluída: {rel['checked']} anúncio(s) verificado(s) e 0 divergências encontradas.",
            "success",
        )
    elif auto_fix:
        flash(
            f"Reconciliação concluída: {rel['drifts_found']} divergência(s) detectada(s) e {rel['fixed']} corrigida(s) automaticamente.",
            "success",
        )
    else:
        flash(
            f"Atenção: {rel['drifts_found']} divergência(s) de saldo detectada(s) em {rel['checked']} anúncio(s). Revise e corrija abaixo.",
            "warning",
        )

    destino = "integration.mappings" if origem == "mappings" else "integration.index"
    return redirect(url_for(destino))


@integration_bp.route("/fix-drifts", methods=["POST"])
@login_required
@role_required(["owner", "manager"])
def fix_drifts():
    store_id = session.get("store_id")
    canal = request.form.get("channel", "").strip().lower() or None
    raw_lid = request.form.get("listing_id", "").strip()
    listing_id = int(raw_lid) if raw_lid.isdigit() else None

    res = SyncEngine.corrigir_divergencias(store_id=store_id, channel=canal, listing_id=listing_id)
    if res["succeeded"] > 0:
        flash(
            f"{res['succeeded']} anúncio(s) re-sincronizado(s) com o estoque físico do Stoppa Core.",
            "success",
        )
    elif res["queued"] == 0:
        flash("Nenhuma divergência pendente para corrigir.", "info")
    else:
        flash("Os jobs de correção foram enfileirados, mas houve falha na comunicação com o canal.", "warning")

    return redirect(url_for("integration.mappings"))


@integration_bp.route("/mappings")
@login_required
@role_required(["owner", "manager"])
def mappings():
    import math

    store_id = session.get("store_id")
    channel = request.args.get("channel", "").strip().lower() or None
    only_drift = request.args.get("drift") == "1"
    busca = request.args.get("q", "").strip() or None
    pagina = max(1, request.args.get("page", 1, type=int))
    por_pagina = 25

    connections = ChannelConnection.listar_por_loja(store_id)
    all_listings = ChannelListing.listar_por_loja(
        store_id=store_id,
        channel=channel,
        apenas_divergentes=only_drift,
        busca=busca,
    )
    total_listings = len(all_listings)
    total_paginas = max(1, math.ceil(total_listings / por_pagina))
    if pagina > total_paginas:
        pagina = total_paginas
    inicio = (pagina - 1) * por_pagina
    listings = all_listings[inicio : inicio + por_pagina]

    variantes = ChannelListing.listar_variantes_catalogo(store_id)
    resumo_canais = ChannelListing.resumo_por_canal(store_id)
    total_divergencias = sum(v["drifted"] for v in resumo_canais.values())

    return render_template(
        "integrations/mappings.html",
        connections=connections,
        listings=listings,
        variantes=variantes,
        ordered_channels=ORDERED_CHANNELS,
        selected_channel=channel or "",
        only_drift=only_drift,
        busca=busca or "",
        total_divergencias=total_divergencias,
        pagina=pagina,
        total_paginas=total_paginas,
        total_listings=total_listings,
    )


@integration_bp.route("/mappings/save", methods=["POST"])
@login_required
@role_required(["owner", "manager"])
def save_mapping():
    store_id = session.get("store_id")
    try:
        variant_id = parse_inteiro_estrito(request.form.get("variant_id"), "Variante", permitir_zero=False)
        channel = request.form.get("channel", "").strip().lower()
        external_item_id = request.form.get("external_item_id", "").strip()
        external_variation_id = request.form.get("external_variation_id", "").strip()
        external_sku = request.form.get("external_sku", "").strip()
        stock_buffer = parse_inteiro_estrito(
            request.form.get("stock_buffer") or "0",
            "Estoque de segurança",
            permitir_zero=True,
        )
        raw_price = request.form.get("price_override", "").strip()
        price_override = (
            parse_float_finito(raw_price, "Preço específico", permitir_zero=False)
            if raw_price
            else None
        )
        is_active = request.form.get("is_active", "1") == "1"

        listing = ChannelListing.vincular_ou_atualizar(
            store_id=store_id,
            variant_id=variant_id,
            channel=channel,
            external_item_id=external_item_id,
            external_variation_id=external_variation_id or None,
            external_sku=external_sku or None,
            price_override=price_override,
            stock_buffer=stock_buffer,
            is_active=is_active,
        )
        SyncEngine.enfileirar_propagacao_variante(
            store_id=store_id,
            variant_id=variant_id,
            trigger_source="mapping_saved",
        )
        if price_override is not None:
            SyncEngine.enfileirar_propagacao_preco(
                store_id=store_id,
                variant_id=variant_id,
                trigger_source="mapping_price_override",
                channel=channel,
            )
        SyncEngine.disparar_se_auto(store_id)
        flash(
            f"Vínculo salvo para o SKU {listing.sku} em {listing.channel_label} ({listing.external_item_id}).",
            "success",
        )
    except ValueError as e:
        flash(str(e), "danger")

    return redirect(url_for("integration.mappings"))


@integration_bp.route("/mappings/auto-match", methods=["POST"])
@login_required
@role_required(["owner", "manager"])
def auto_match():
    store_id = session.get("store_id")
    criados = ChannelListing.auto_vincular_por_sku(store_id)
    if criados > 0:
        flash(f"{criados} vínculo(s) automático(s) criado(s) por correspondência de SKU nos canais conectados!", "success")
    else:
        flash(
            "Nenhum novo vínculo gerado (verifique se há canais conectados e produtos ativos sem anúncio vinculado).",
            "info",
        )
    return redirect(url_for("integration.mappings"))


@integration_bp.route("/mappings/<int:listing_id>/delete", methods=["POST"])
@login_required
@role_required(["owner", "manager"])
def delete_mapping(listing_id):
    store_id = session.get("store_id")
    if ChannelListing.desvincular(listing_id, store_id):
        flash("Vínculo de anúncio removido com sucesso.", "success")
    else:
        flash("Vínculo não encontrado nesta loja.", "warning")
    return redirect(url_for("integration.mappings"))


@integration_bp.route("/mappings/<int:listing_id>/simulate-drift", methods=["POST"])
@login_required
@role_required(["owner", "manager"])
def simulate_drift(listing_id):
    store_id = session.get("store_id")
    listing = ChannelListing.buscar_por_id(listing_id, store_id)
    if not listing:
        flash("Anúncio não localizado.", "danger")
        return redirect(url_for("integration.mappings"))

    conn_obj = ChannelConnection.buscar_por_canal(store_id, listing.channel)
    if not conn_obj or conn_obj.mode != "sandbox":
        flash(
            f"A simulação de drift só é permitida no modo Sandbox ({listing.channel_label} está em Produção).",
            "warning",
        )
        return redirect(url_for("integration.mappings"))
    if conn_obj.status != "connected":
        flash(
            f"Conecte o canal {listing.channel_label} antes de simular e reconciliar divergências.",
            "warning",
        )
        return redirect(url_for("integration.mappings"))

    falso_saldo = listing.effective_stock + 7
    ChannelListing.simular_divergencia_remota(listing_id, store_id, falso_saldo)
    SyncLog.registrar(
        store_id=store_id,
        channel=listing.channel,
        event_type="drift_sim",
        direction="inbound",
        status="warning",
        variant_id=listing.variant_id,
        message=(
            f"[Sandbox] Edição externa simulada em {listing.channel_label} ({listing.external_item_id}): "
            f"estoque remoto alterado para {falso_saldo} un."
        ),
    )
    SyncEngine.reconciliar_divergencias(store_id=store_id, channel=listing.channel, auto_corrigir=False)
    flash(
        f"Divergência simulada em {listing.channel_label} ({listing.sku}): saldo remoto = {falso_saldo} un vs interno = {listing.effective_stock} un.",
        "warning",
    )
    return redirect(url_for("integration.mappings", drift="1"))


@integration_bp.route("/logs")
@login_required
@role_required(["owner", "manager"])
def logs():
    store_id = session.get("store_id")
    status_job = request.args.get("job_status", "").strip().lower() or None
    channel_log = request.args.get("channel", "").strip().lower() or None

    jobs = SyncJob.listar_por_loja(store_id, status=status_job, limite=40)
    eventos = SyncLog.listar_por_loja(store_id, channel=channel_log, limite=60)
    metricas_fila = SyncJob.obter_metricas(store_id)
    variantes = ChannelListing.listar_variantes_catalogo(store_id)

    return render_template(
        "integrations/logs.html",
        jobs=jobs,
        eventos=eventos,
        metricas_fila=metricas_fila,
        variantes=variantes,
        ordered_channels=ORDERED_CHANNELS,
        channel_names=VALID_CHANNEL_MAP,
        selected_job_status=status_job or "",
        selected_channel=channel_log or "",
    )


@integration_bp.route("/queue/process", methods=["POST"])
@login_required
@role_required(["owner", "manager"])
def process_queue():
    store_id = session.get("store_id")
    res = SyncEngine.processar_fila(store_id, limite=100, ignorar_backoff=True)
    flash(
        f"Fila processada: {res['processed']} job(s) executado(s) ({res['succeeded']} sucesso, {res['failed']} retry, {res['dead_letter']} dead-letter).",
        "success" if res["failed"] == 0 and res["dead_letter"] == 0 else "warning",
    )
    return redirect(url_for("integration.logs"))


@integration_bp.route("/jobs/<int:job_id>/retry", methods=["POST"])
@login_required
@role_required(["owner", "manager"])
def retry_job(job_id):
    store_id = session.get("store_id")
    if SyncJob.reativar_para_fila(job_id, store_id):
        res = SyncEngine.processar_fila(store_id, limite=20, ignorar_backoff=True)
        if res["succeeded"] > 0:
            flash("Job reprocessado e confirmado com sucesso no canal!", "success")
        else:
            flash("Job reprocessado, mas o canal retornou falha novamente.", "warning")
    else:
        flash("Job não encontrado.", "danger")
    return redirect(url_for("integration.logs"))


@integration_bp.route("/simulate-race", methods=["POST"])
@login_required
@role_required(["owner", "manager"])
def simulate_race():
    """
    Simula dois pedidos simultâneos disputando o estoque atual da variante escolhida
    (ex.: última peça entre dois marketplaces) para demonstrar trava atômica + propagação.
    """
    store_id = session.get("store_id")
    user_id = session.get("user_id")

    channel_a = request.form.get("channel_a", "shopee").strip().lower()
    channel_b = request.form.get("channel_b", "mercadolivre").strip().lower()
    if channel_a not in VALID_CHANNEL_MAP or channel_b not in VALID_CHANNEL_MAP:
        flash("Selecione canais válidos para a simulação de corrida.", "danger")
        return redirect(url_for("integration.logs"))
    if channel_a == channel_b:
        flash("Escolha dois canais diferentes para simular uma corrida multicanal.", "warning")
        return redirect(url_for("integration.logs"))

    try:
        variant_id = parse_inteiro_estrito(request.form.get("variant_id"), "Variante", permitir_zero=False)
    except ValueError as e:
        flash(str(e), "danger")
        return redirect(url_for("integration.logs"))

    variantes = ChannelListing.listar_variantes_catalogo(store_id)
    alvo = next((v for v in variantes if v["id"] == variant_id), None)
    if not alvo:
        flash("Variante não encontrada ou inativa.", "danger")
        return redirect(url_for("integration.logs"))

    saldo_atual = int(alvo["stock_quantity"] or 0)
    if saldo_atual <= 0:
        flash(
            f"O SKU {alvo['sku']} já está com saldo 0 un. Adicione saldo antes de disparar a corrida.",
            "warning",
        )
        return redirect(url_for("integration.logs"))

    # Ambos os pedidos disparam em paralelo disputando a totalidade do saldo disponível
    import threading
    from concurrent.futures import ThreadPoolExecutor

    qtd_disputada = saldo_atual
    barreira = threading.Barrier(2)

    def _executar_disparo(canal_disparo: str, comprador: str) -> str:
        try:
            barreira.wait(timeout=3.0)
        except threading.BrokenBarrierError:
            pass
        try:
            pedido, criado_agora = Order.criar_pedido_com_baixa(
                store_id=store_id,
                channel=canal_disparo,
                customer_name=comprador,
                items_input=[{"variant_id": variant_id, "quantity": qtd_disputada}],
                status="pago",
                notes="Simulação de Corrida da Última Peça",
                user_id=user_id,
                origem_label="Simulador Corrida",
            )
            if not criado_agora:
                return f"{VALID_CHANNEL_MAP[canal_disparo]} idempotente #{pedido.external_order_id}"
            SyncLog.registrar(
                store_id=store_id,
                channel=canal_disparo,
                event_type="webhook_in",
                direction="inbound",
                status="success",
                variant_id=variant_id,
                message=f"[Corrida Vencida] Pedido #{pedido.external_order_id} reservou {qtd_disputada} un do SKU {alvo['sku']}.",
            )
            return f"{VALID_CHANNEL_MAP[canal_disparo]} confirmou #{pedido.external_order_id}"
        except InsufficientStockError as e:
            SyncLog.registrar(
                store_id=store_id,
                channel=canal_disparo,
                event_type="webhook_in",
                direction="inbound",
                status="warning",
                variant_id=variant_id,
                message=f"[Overselling Bloqueado] {VALID_CHANNEL_MAP[canal_disparo]} barrado pela trava atômica ({e.available} un disponíveis para {e.requested} un solicitadas).",
            )
            return f"{VALID_CHANNEL_MAP[canal_disparo]} bloqueado (0 overselling)"
        except (OrderValidationError, OrderNotFoundError) as e:
            return f"{VALID_CHANNEL_MAP[canal_disparo]} erro: {e}"

    with ThreadPoolExecutor(max_workers=2) as pool:
        f_a = pool.submit(_executar_disparo, channel_a, f"Comprador {VALID_CHANNEL_MAP[channel_a]}")
        f_b = pool.submit(_executar_disparo, channel_b, f"Comprador {VALID_CHANNEL_MAP[channel_b]}")
        resultados = [f_a.result(), f_b.result()]

    flash(" · ".join(resultados) + " — demais canais conectados atualizados para 0 un!", "success")
    return redirect(url_for("integration.logs"))
