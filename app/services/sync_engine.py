from flask import current_app
from config import Config
from app.database import DatabaseConnection
from app.integrations.registry import get_connector
from app.models.channel_connection_model import ChannelConnection, VALID_CHANNEL_MAP
from app.models.channel_listing_model import ChannelListing
from app.models.sync_job_model import SyncJob, SyncLog
from app.utils.helpers import utc_now_str


class SyncEngine:
    """
    Motor central de sincronização multicanal do Stoppa Core:
    - Enfileiramento atômico (Transactional Outbox) com coalescência de jobs pendentes
    - Processamento com backoff exponencial e fila dead_letter
    - Detector e corretor de divergências de saldo remoto (Reconciliação / Drift Check)
    """

    @staticmethod
    def _auto_dispatch_ativo() -> bool:
        try:
            if "SYNC_AUTO_DISPATCH" in current_app.config:
                return bool(current_app.config["SYNC_AUTO_DISPATCH"])
        except RuntimeError:
            pass
        return bool(getattr(Config, "SYNC_AUTO_DISPATCH", True))

    @classmethod
    def disparar_se_auto(cls, store_id: int):
        if cls._auto_dispatch_ativo():
            return cls.processar_fila(store_id, limite=50, ignorar_backoff=False)
        return None

    @classmethod
    def enfileirar_propagacao_variante(
        cls,
        store_id: int,
        variant_id: int,
        trigger_source: str = "stock_change",
        exclude_channel: str = None,
        cursor=None,
    ) -> dict:
        """
        Calcula o saldo efetivo da variante para cada anúncio ativo em canais conectados
        com auto_sync_stock=1 e enfileira (ou coalesce) os jobs de atualização.
        """
        canal_excluido = (exclude_channel or "").strip().lower() or None
        agora = utc_now_str()

        def _exec(c):
            ChannelConnection.garantir_conexoes_padrao(store_id, cursor=c)
            c.execute(
                """
                SELECT pv.id, pv.stock_quantity, pv.price, p.is_active AS product_active
                FROM product_variants pv
                JOIN products p ON pv.product_id = p.id
                WHERE pv.id = ? AND p.store_id = ?
                """,
                (variant_id, store_id),
            )
            v_row = c.fetchone()
            if not v_row:
                return {"enqueued": 0, "coalesced": 0}

            c.execute(
                """
                SELECT cl.*, cc.status AS conn_status, cc.auto_sync_stock
                FROM channel_listings cl
                JOIN channel_connections cc
                  ON cc.store_id = cl.store_id AND cc.channel = cl.channel
                WHERE cl.store_id = ? AND cl.variant_id = ? AND cl.is_active = 1
                """,
                (store_id, variant_id),
            )
            listings = c.fetchall()

            enqueued = 0
            coalesced = 0
            estoque_fisico = int(v_row["stock_quantity"] or 0)
            produto_ativo = int(v_row["product_active"] or 0)

            for cl in listings:
                ativo_efetivo = 1 if (produto_ativo and int(cl["is_active"] or 0)) else 0
                saldo_alvo = ChannelListing.calcular_saldo_efetivo(
                    estoque_fisico,
                    cl["stock_buffer"],
                    ativo_efetivo,
                )

                # Canal onde a própria venda se originou: só ajusta snapshot esperado se não havia divergência prévia
                if canal_excluido and cl["channel"] == canal_excluido and int(cl["stock_buffer"] or 0) == 0:
                    if not int(cl["drift_detected"] or 0):
                        c.execute(
                            """
                            UPDATE channel_listings SET
                                last_pushed_stock = ?,
                                remote_stock_snapshot = ?,
                                sync_status = 'synced',
                                last_synced_at = ?,
                                updated_at = ?
                            WHERE id = ?
                            """,
                            (saldo_alvo, saldo_alvo, agora, agora, cl["id"]),
                        )
                    continue

                if cl["conn_status"] != "connected" or not int(cl["auto_sync_stock"] or 0):
                    continue

                _, foi_coalescido = SyncJob.enfileirar_ou_coalescer(
                    store_id=store_id,
                    variant_id=variant_id,
                    channel=cl["channel"],
                    job_type="stock_push",
                    listing_id=cl["id"],
                    target_stock=saldo_alvo,
                    trigger_source=trigger_source,
                    cursor=c,
                )
                if foi_coalescido:
                    coalesced += 1
                else:
                    enqueued += 1

            return {"enqueued": enqueued, "coalesced": coalesced}

        if cursor:
            return _exec(cursor)

        with DatabaseConnection(immediate=True) as conn:
            return _exec(conn.cursor())

    @classmethod
    def enfileirar_propagacao_preco(
        cls,
        store_id: int,
        variant_id: int,
        trigger_source: str = "price_change",
        channel: str = None,
        cursor=None,
    ) -> dict:
        """
        Enfileira jobs 'price_push' com coalescência para os anúncios ativos da variante
        em canais conectados sempre que o preço base ou price_override mudar.
        """
        canal_filtro = (channel or "").strip().lower() or None

        def _exec(c):
            ChannelConnection.garantir_conexoes_padrao(store_id, cursor=c)
            c.execute(
                """
                SELECT pv.id, pv.price
                FROM product_variants pv
                JOIN products p ON pv.product_id = p.id
                WHERE pv.id = ? AND p.store_id = ?
                """,
                (variant_id, store_id),
            )
            v_row = c.fetchone()
            if not v_row:
                return {"enqueued": 0, "coalesced": 0}

            sql = """
                SELECT cl.*, cc.status AS conn_status
                FROM channel_listings cl
                JOIN channel_connections cc
                  ON cc.store_id = cl.store_id AND cc.channel = cl.channel
                WHERE cl.store_id = ? AND cl.variant_id = ? AND cl.is_active = 1
            """
            params = [store_id, variant_id]
            if canal_filtro:
                sql += " AND cl.channel = ?"
                params.append(canal_filtro)

            c.execute(sql, tuple(params))
            enqueued = 0
            coalesced = 0
            base_price = round(float(v_row["price"] or 0.0), 2)

            for cl in c.fetchall():
                if cl["conn_status"] != "connected":
                    continue
                preco_alvo = (
                    round(float(cl["price_override"]), 2)
                    if cl["price_override"] is not None
                    else base_price
                )
                _, foi_coalescido = SyncJob.enfileirar_ou_coalescer(
                    store_id=store_id,
                    variant_id=variant_id,
                    channel=cl["channel"],
                    job_type="price_push",
                    listing_id=cl["id"],
                    target_price=preco_alvo,
                    trigger_source=trigger_source,
                    cursor=c,
                )
                if foi_coalescido:
                    coalesced += 1
                else:
                    enqueued += 1

            return {"enqueued": enqueued, "coalesced": coalesced}

        if cursor:
            return _exec(cursor)

        with DatabaseConnection(immediate=True) as conn:
            return _exec(conn.cursor())

    @classmethod
    def processar_fila(cls, store_id: int, limite: int = 50, ignorar_backoff: bool = False) -> dict:
        prontos = SyncJob.reservar_lote_para_processamento(
            store_id, limite=limite, ignorar_backoff=ignorar_backoff
        )
        resumo = {"processed": 0, "succeeded": 0, "failed": 0, "dead_letter": 0}

        for job in prontos:
            resumo["processed"] += 1
            conn_obj = ChannelConnection.buscar_por_canal(store_id, job.channel)
            listing = ChannelListing.buscar_por_id(job.listing_id, store_id) if job.listing_id else None

            if not listing:
                ativos = ChannelListing.listar_ativos_por_variante(store_id, job.variant_id)
                listing = next((item for item in ativos if item.channel == job.channel), None)

            if not conn_obj or conn_obj.status != "connected":
                msg = f"Canal {job.channel_label} desconectado no momento do envio."
                st = SyncJob.marcar_falha(job.id, store_id, msg, latency_ms=0)
                SyncLog.registrar(
                    store_id=store_id,
                    channel=job.channel,
                    event_type=job.job_type,
                    status="error",
                    message=msg,
                    job_id=job.id,
                    variant_id=job.variant_id,
                )
                resumo["dead_letter" if st == "dead_letter" else "failed"] += 1
                continue

            if not listing:
                msg = f"Anúncio externo não encontrado para o SKU no canal {job.channel_label}."
                st = SyncJob.marcar_falha(job.id, store_id, msg, latency_ms=0)
                SyncLog.registrar(
                    store_id=store_id,
                    channel=job.channel,
                    event_type=job.job_type,
                    status="error",
                    message=msg,
                    job_id=job.id,
                    variant_id=job.variant_id,
                )
                resumo["dead_letter" if st == "dead_letter" else "failed"] += 1
                continue

            connector = get_connector(conn_obj)
            if job.job_type == "price_push":
                preco_alvo = job.target_price if job.target_price is not None else listing.effective_price
                res = connector.push_price(listing, preco_alvo)
            else:
                saldo_alvo = job.target_stock if job.target_stock is not None else listing.effective_stock
                res = connector.push_stock(listing, saldo_alvo)

            agora = utc_now_str()
            if res.ok:
                SyncJob.marcar_sucesso(job.id, store_id, latency_ms=res.latency_ms)
                with DatabaseConnection(immediate=True) as db:
                    c = db.cursor()
                    if job.job_type == "stock_push":
                        saldo_confirmado = res.remote_stock if res.remote_stock is not None else job.target_stock
                        c.execute(
                            """
                            UPDATE channel_listings SET
                                sync_status = 'synced',
                                last_pushed_stock = ?,
                                remote_stock_snapshot = ?,
                                drift_detected = 0,
                                last_synced_at = ?,
                                last_error = NULL,
                                updated_at = ?
                            WHERE id = ? AND store_id = ?
                            """,
                            (saldo_confirmado, saldo_confirmado, agora, agora, listing.id, store_id),
                        )
                    else:
                        c.execute(
                            """
                            UPDATE channel_listings SET
                                sync_status = 'synced',
                                last_synced_at = ?,
                                last_error = NULL,
                                updated_at = ?
                            WHERE id = ? AND store_id = ?
                            """,
                            (agora, agora, listing.id, store_id),
                        )
                    c.execute(
                        """
                        UPDATE channel_connections SET
                            last_sync_at = ?,
                            last_error = NULL,
                            updated_at = ?
                        WHERE store_id = ? AND channel = ?
                        """,
                        (agora, agora, store_id, job.channel),
                    )

                nota_coalesce = f" [coalescido x{job.coalesced_count}]" if job.coalesced_count > 0 else ""
                SyncLog.registrar(
                    store_id=store_id,
                    channel=job.channel,
                    event_type=job.job_type,
                    status="success",
                    message=f"{res.message}{nota_coalesce}",
                    job_id=job.id,
                    variant_id=job.variant_id,
                    payload_summary=res.payload_summary,
                    latency_ms=res.latency_ms,
                )
                resumo["succeeded"] += 1
            else:
                novo_status = SyncJob.marcar_falha(job.id, store_id, res.message, latency_ms=res.latency_ms)
                with DatabaseConnection(immediate=True) as db:
                    c = db.cursor()
                    c.execute(
                        """
                        UPDATE channel_listings SET
                            sync_status = 'error',
                            last_error = ?,
                            updated_at = ?
                        WHERE id = ? AND store_id = ?
                        """,
                        (res.message, agora, listing.id, store_id),
                    )
                    c.execute(
                        """
                        UPDATE channel_connections SET
                            last_error = ?,
                            updated_at = ?
                        WHERE store_id = ? AND channel = ?
                        """,
                        (res.message, agora, store_id, job.channel),
                    )

                sufixo = " (movido para dead_letter)" if novo_status == "dead_letter" else " (agendado para retry)"
                SyncLog.registrar(
                    store_id=store_id,
                    channel=job.channel,
                    event_type=job.job_type,
                    status="error",
                    message=f"{res.message}{sufixo}",
                    job_id=job.id,
                    variant_id=job.variant_id,
                    payload_summary=res.payload_summary,
                    latency_ms=res.latency_ms,
                )
                resumo["dead_letter" if novo_status == "dead_letter" else "failed"] += 1

        return resumo

    @classmethod
    def testar_conexao_canal(cls, store_id: int, channel: str):
        conn_obj = ChannelConnection.buscar_por_canal(store_id, channel)
        if not conn_obj:
            raise ValueError(f"Canal '{channel}' inválido.")
        connector = get_connector(conn_obj)
        res = connector.test_connection()
        ChannelConnection.registrar_resultado_conexao(
            store_id=store_id,
            channel=conn_obj.channel,
            sucesso=res.ok,
            mensagem_erro=None if res.ok else res.message,
        )
        SyncLog.registrar(
            store_id=store_id,
            channel=conn_obj.channel,
            event_type="connection_test",
            direction="internal",
            status="success" if res.ok else "error",
            message=res.message,
            payload_summary=res.payload_summary,
            latency_ms=res.latency_ms,
        )
        return res

    @classmethod
    def reconciliar_divergencias(
        cls,
        store_id: int,
        channel: str = None,
        auto_corrigir: bool = False,
    ) -> dict:
        """
        Consulta o saldo remoto nos canais conectados via fetch_remote_stock(),
        compara com o saldo efetivo interno do Stoppa Core e sinaliza drift_detected=1
        quando houver divergência. Se auto_corrigir=True, enfileira e corrige imediatamente.
        """
        canais = (
            [ChannelConnection.buscar_por_canal(store_id, channel)]
            if channel and channel in VALID_CHANNEL_MAP
            else ChannelConnection.listar_por_loja(store_id)
        )
        canais = [c for c in canais if c and c.status == "connected"]

        relatorio = {"checked": 0, "drifts_found": 0, "fixed": 0, "errors": 0}
        agora = utc_now_str()

        for conn_obj in canais:
            connector = get_connector(conn_obj)
            listings = ChannelListing.listar_por_loja(store_id, channel=conn_obj.channel)

            for listing in listings:
                if not listing.is_active:
                    continue
                relatorio["checked"] += 1
                res = connector.fetch_remote_stock(listing)
                if not res.ok:
                    relatorio["errors"] += 1
                    SyncLog.registrar(
                        store_id=store_id,
                        channel=conn_obj.channel,
                        event_type="reconcile",
                        direction="inbound",
                        status="error",
                        message=res.message,
                        variant_id=listing.variant_id,
                        latency_ms=res.latency_ms,
                    )
                    continue

                remoto = res.remote_stock
                esperado = listing.effective_stock
                if remoto is None:
                    # Anúncio ainda nunca recebeu push nem possui leitura remota confirmada
                    divergiu = True
                else:
                    remoto = int(remoto)
                    divergiu = remoto != esperado

                with DatabaseConnection(immediate=True) as db:
                    c = db.cursor()
                    c.execute(
                        """
                        UPDATE channel_listings SET
                            remote_stock_snapshot = COALESCE(?, remote_stock_snapshot),
                            drift_detected = ?,
                            sync_status = CASE
                                WHEN ? = 1 THEN 'pending'
                                WHEN sync_status = 'error' THEN 'error'
                                ELSE 'synced'
                            END,
                            updated_at = ?
                        WHERE id = ? AND store_id = ?
                        """,
                        (remoto, 1 if divergiu else 0, 1 if divergiu else 0, agora, listing.id, store_id),
                    )

                if divergiu:
                    relatorio["drifts_found"] += 1
                    SyncLog.registrar(
                        store_id=store_id,
                        channel=conn_obj.channel,
                        event_type="reconcile",
                        direction="inbound",
                        status="warning",
                        message=(
                            f"Divergência detectada no SKU {listing.sku} ({listing.external_item_id}): "
                            f"remoto={remoto} un vs esperado={esperado} un."
                        ),
                        variant_id=listing.variant_id,
                        payload_summary=res.payload_summary,
                        latency_ms=res.latency_ms,
                    )
                    if auto_corrigir:
                        SyncJob.enfileirar_ou_coalescer(
                            store_id=store_id,
                            variant_id=listing.variant_id,
                            channel=conn_obj.channel,
                            job_type="stock_push",
                            listing_id=listing.id,
                            target_stock=esperado,
                            trigger_source="reconcile_fix",
                        )

            with DatabaseConnection(immediate=True) as db:
                db.cursor().execute(
                    "UPDATE channel_connections SET last_reconciled_at = ?, updated_at = ? WHERE store_id = ? AND channel = ?",
                    (agora, agora, store_id, conn_obj.channel),
                )

        if auto_corrigir and relatorio["drifts_found"] > 0:
            exec_res = cls.processar_fila(store_id, limite=100, ignorar_backoff=True)
            relatorio["fixed"] = exec_res["succeeded"]

        return relatorio

    @classmethod
    def corrigir_divergencias(cls, store_id: int, channel: str = None, listing_id: int = None) -> dict:
        if listing_id:
            alvo = ChannelListing.buscar_por_id(listing_id, store_id)
            divergentes = [alvo] if alvo else []
        else:
            divergentes = ChannelListing.listar_por_loja(
                store_id=store_id,
                channel=channel,
                apenas_divergentes=True,
            )

        enfileirados = 0
        for listing in divergentes:
            if not listing or not listing.is_active:
                continue
            SyncJob.enfileirar_ou_coalescer(
                store_id=store_id,
                variant_id=listing.variant_id,
                channel=listing.channel,
                job_type="stock_push",
                listing_id=listing.id,
                target_stock=listing.effective_stock,
                trigger_source="drift_correction",
            )
            enfileirados += 1

        exec_res = cls.processar_fila(store_id, limite=max(50, enfileirados), ignorar_backoff=True)
        return {"queued": enfileirados, **exec_res}
