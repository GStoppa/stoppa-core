from datetime import timedelta
from app.database import DatabaseConnection
from app.models.channel_connection_model import VALID_CHANNEL_MAP
from app.utils.helpers import utc_now, utc_now_str


class SyncJob:
    def __init__(
        self,
        store_id: int,
        variant_id: int,
        channel: str,
        job_type: str = "stock_push",
        listing_id: int = None,
        target_stock: int = None,
        target_price: float = None,
        trigger_source: str = None,
        status: str = "pending",
        coalesced_count: int = 0,
        attempts: int = 0,
        max_attempts: int = 3,
        next_retry_at: str = None,
        last_error: str = None,
        latency_ms: int = None,
        id: int = None,
        created_at: str = None,
        updated_at: str = None,
        sku: str = None,
        product_name: str = None,
        external_item_id: str = None,
    ):
        self.id = id
        self.store_id = int(store_id)
        self.variant_id = int(variant_id)
        self.listing_id = listing_id
        self.channel = (channel or "").strip().lower()
        self.job_type = job_type or "stock_push"
        self.target_stock = int(target_stock) if target_stock is not None else None
        self.target_price = float(target_price) if target_price is not None else None
        self.trigger_source = trigger_source
        self.status = status or "pending"
        self.coalesced_count = int(coalesced_count or 0)
        self.attempts = int(attempts or 0)
        self.max_attempts = int(max_attempts or 3)
        self.next_retry_at = next_retry_at
        self.last_error = last_error
        self.latency_ms = int(latency_ms) if latency_ms is not None else None
        agora = utc_now_str()
        self.created_at = created_at or agora
        self.updated_at = updated_at or agora
        self.sku = sku
        self.product_name = product_name
        self.external_item_id = external_item_id

    @property
    def channel_label(self) -> str:
        return VALID_CHANNEL_MAP.get(self.channel, self.channel)

    @classmethod
    def _from_row(cls, row):
        keys = row.keys()
        return cls(
            id=row["id"],
            store_id=row["store_id"],
            variant_id=row["variant_id"],
            listing_id=row["listing_id"],
            channel=row["channel"],
            job_type=row["job_type"],
            target_stock=row["target_stock"],
            target_price=row["target_price"],
            trigger_source=row["trigger_source"],
            status=row["status"],
            coalesced_count=row["coalesced_count"],
            attempts=row["attempts"],
            max_attempts=row["max_attempts"],
            next_retry_at=row["next_retry_at"],
            last_error=row["last_error"],
            latency_ms=row["latency_ms"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            sku=row["sku"] if "sku" in keys else None,
            product_name=row["product_name"] if "product_name" in keys else None,
            external_item_id=row["external_item_id"] if "external_item_id" in keys else None,
        )

    @classmethod
    def enfileirar_ou_coalescer(
        cls,
        store_id: int,
        variant_id: int,
        channel: str,
        job_type: str = "stock_push",
        listing_id: int = None,
        target_stock: int = None,
        target_price: float = None,
        trigger_source: str = "manual",
        max_attempts: int = 3,
        cursor=None,
    ) -> tuple[int, bool]:
        """
        Enfileira um job ou coalesce em um job 'pending' já existente para a mesma
        tupla (store_id, variant_id, channel, job_type).
        Retorna (job_id, coalescido: bool).
        """
        agora = utc_now_str()
        canal = (channel or "").strip().lower()

        def _exec(c):
            c.execute(
                """
                SELECT id FROM sync_jobs
                WHERE store_id = ? AND variant_id = ? AND channel = ? AND job_type = ?
                  AND status = 'pending'
                """,
                (store_id, variant_id, canal, job_type),
            )
            existente = c.fetchone()
            if existente:
                c.execute(
                    """
                    UPDATE sync_jobs SET
                        listing_id = COALESCE(?, listing_id),
                        target_stock = COALESCE(?, target_stock),
                        target_price = COALESCE(?, target_price),
                        trigger_source = ?,
                        coalesced_count = coalesced_count + 1,
                        next_retry_at = NULL,
                        updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        listing_id,
                        target_stock,
                        target_price,
                        trigger_source,
                        agora,
                        existente["id"],
                    ),
                )
                return existente["id"], True

            c.execute(
                """
                INSERT INTO sync_jobs (
                    store_id, variant_id, listing_id, channel, job_type,
                    target_stock, target_price, trigger_source, status,
                    coalesced_count, attempts, max_attempts, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending', 0, 0, ?, ?, ?)
                """,
                (
                    store_id,
                    variant_id,
                    listing_id,
                    canal,
                    job_type,
                    target_stock,
                    target_price,
                    trigger_source,
                    max_attempts,
                    agora,
                    agora,
                ),
            )
            return c.lastrowid, False

        if cursor:
            return _exec(cursor)

        with DatabaseConnection(immediate=True) as conn:
            return _exec(conn.cursor())

    @classmethod
    def reservar_lote_para_processamento(
        cls,
        store_id: int,
        limite: int = 50,
        ignorar_backoff: bool = False,
    ) -> list:
        """
        Reserva atomicamente (BEGIN IMMEDIATE) um lote de jobs prontos, promovendo-os
        para status='processing' antes de liberá-los ao worker. Isso impede envio duplicado
        e evita Lost Update quando um novo ajuste chega durante a chamada externa.
        """
        agora_dt = utc_now()
        agora = agora_dt.strftime("%Y-%m-%d %H:%M:%S")
        corte_orfao = (agora_dt - timedelta(minutes=5)).strftime("%Y-%m-%d %H:%M:%S")

        with DatabaseConnection(immediate=True) as conn:
            cursor = conn.cursor()

            # Recupera eventuais jobs órfãos presos em 'processing' após queda de processo
            cursor.execute(
                """
                UPDATE sync_jobs
                SET status = 'failed', next_retry_at = ?, updated_at = ?
                WHERE store_id = ? AND status = 'processing' AND updated_at <= ?
                """,
                (agora, agora, store_id, corte_orfao),
            )

            if ignorar_backoff:
                filtro_tempo = "sj.status IN ('pending', 'failed')"
                params = (store_id, limite)
            else:
                filtro_tempo = (
                    "(sj.status = 'pending' OR (sj.status = 'failed' AND (sj.next_retry_at IS NULL OR sj.next_retry_at <= ?)))"
                )
                params = (store_id, agora, limite)

            cursor.execute(
                f"""
                SELECT sj.*, pv.sku, p.name AS product_name, cl.external_item_id
                FROM sync_jobs sj
                JOIN product_variants pv ON sj.variant_id = pv.id
                JOIN products p ON pv.product_id = p.id
                LEFT JOIN channel_listings cl ON sj.listing_id = cl.id
                WHERE sj.store_id = ? AND {filtro_tempo}
                ORDER BY sj.id ASC
                LIMIT ?
                """,
                params,
            )
            rows = cursor.fetchall()
            if not rows:
                return []

            ids = [r["id"] for r in rows]
            placeholders = ",".join(["?"] * len(ids))
            cursor.execute(
                f"UPDATE sync_jobs SET status = 'processing', updated_at = ? WHERE store_id = ? AND id IN ({placeholders})",
                tuple([agora, store_id] + ids),
            )

            jobs = []
            for r in rows:
                j = cls._from_row(r)
                j.status = "processing"
                jobs.append(j)
            return jobs

    @classmethod
    def buscar_prontos(cls, store_id: int, limite: int = 50, ignorar_backoff: bool = False) -> list:
        agora = utc_now_str()
        with DatabaseConnection() as conn:
            cursor = conn.cursor()
            if ignorar_backoff:
                filtro_tempo = "sj.status IN ('pending', 'failed')"
                params = (store_id, limite)
            else:
                filtro_tempo = (
                    "(sj.status = 'pending' OR (sj.status = 'failed' AND (sj.next_retry_at IS NULL OR sj.next_retry_at <= ?)))"
                )
                params = (store_id, agora, limite)

            cursor.execute(
                f"""
                SELECT sj.*, pv.sku, p.name AS product_name, cl.external_item_id
                FROM sync_jobs sj
                JOIN product_variants pv ON sj.variant_id = pv.id
                JOIN products p ON pv.product_id = p.id
                LEFT JOIN channel_listings cl ON sj.listing_id = cl.id
                WHERE sj.store_id = ? AND {filtro_tempo}
                ORDER BY sj.id ASC
                LIMIT ?
                """,
                params,
            )
            return [cls._from_row(r) for r in cursor.fetchall()]

    @classmethod
    def marcar_sucesso(cls, job_id: int, store_id: int, latency_ms: int = 0):
        agora = utc_now_str()
        with DatabaseConnection(immediate=True) as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                UPDATE sync_jobs SET
                    status = 'success',
                    attempts = attempts + 1,
                    latency_ms = ?,
                    last_error = NULL,
                    next_retry_at = NULL,
                    updated_at = ?
                WHERE id = ? AND store_id = ?
                """,
                (max(0, int(latency_ms or 0)), agora, job_id, store_id),
            )

    @classmethod
    def marcar_falha(cls, job_id: int, store_id: int, erro: str, latency_ms: int = 0) -> str:
        """
        Incrementa tentativas e aplica backoff exponencial (2^attempts segundos).
        Se atingir max_attempts, move para 'dead_letter'. Retorna o novo status.
        """
        agora_dt = utc_now()
        agora = agora_dt.strftime("%Y-%m-%d %H:%M:%S")
        with DatabaseConnection(immediate=True) as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT attempts, max_attempts FROM sync_jobs WHERE id = ? AND store_id = ?",
                (job_id, store_id),
            )
            row = cursor.fetchone()
            if not row:
                return "not_found"

            tentativas = int(row["attempts"] or 0) + 1
            max_tent = int(row["max_attempts"] or 3)

            if tentativas >= max_tent:
                novo_status = "dead_letter"
                proximo_retry = None
            else:
                novo_status = "failed"
                atraso_seg = min(300, 2 ** tentativas)
                proximo_retry = (agora_dt + timedelta(seconds=atraso_seg)).strftime("%Y-%m-%d %H:%M:%S")

            cursor.execute(
                """
                UPDATE sync_jobs SET
                    status = ?,
                    attempts = ?,
                    next_retry_at = ?,
                    last_error = ?,
                    latency_ms = ?,
                    updated_at = ?
                WHERE id = ? AND store_id = ?
                """,
                (
                    novo_status,
                    tentativas,
                    proximo_retry,
                    erro,
                    max(0, int(latency_ms or 0)),
                    agora,
                    job_id,
                    store_id,
                ),
            )
            return novo_status

    @classmethod
    def reativar_para_fila(cls, job_id: int, store_id: int) -> bool:
        agora = utc_now_str()
        with DatabaseConnection(immediate=True) as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT variant_id, channel, job_type FROM sync_jobs WHERE id = ? AND store_id = ?",
                (job_id, store_id),
            )
            alvo = cursor.fetchone()
            if not alvo:
                return False

            # Se já houver outro pending igual, remove o dead_letter/failed antigo e mantém o mais recente
            cursor.execute(
                """
                SELECT id FROM sync_jobs
                WHERE store_id = ? AND variant_id = ? AND channel = ? AND job_type = ?
                  AND status = 'pending' AND id != ?
                """,
                (store_id, alvo["variant_id"], alvo["channel"], alvo["job_type"], job_id),
            )
            if cursor.fetchone():
                cursor.execute("DELETE FROM sync_jobs WHERE id = ? AND store_id = ?", (job_id, store_id))
                return True

            cursor.execute(
                """
                UPDATE sync_jobs SET
                    status = 'pending',
                    attempts = 0,
                    next_retry_at = NULL,
                    last_error = NULL,
                    updated_at = ?
                WHERE id = ? AND store_id = ?
                """,
                (agora, job_id, store_id),
            )
            return cursor.rowcount > 0

    @classmethod
    def listar_por_loja(cls, store_id: int, status: str = None, limite: int = 40) -> list:
        with DatabaseConnection() as conn:
            cursor = conn.cursor()
            sql = """
                SELECT sj.*, pv.sku, p.name AS product_name, cl.external_item_id
                FROM sync_jobs sj
                JOIN product_variants pv ON sj.variant_id = pv.id
                JOIN products p ON pv.product_id = p.id
                LEFT JOIN channel_listings cl ON sj.listing_id = cl.id
                WHERE sj.store_id = ?
            """
            params = [store_id]
            if status in ("pending", "processing", "success", "failed", "dead_letter"):
                sql += " AND sj.status = ?"
                params.append(status)
            sql += " ORDER BY sj.id DESC LIMIT ?"
            params.append(limite)
            cursor.execute(sql, tuple(params))
            return [cls._from_row(r) for r in cursor.fetchall()]

    @classmethod
    def obter_metricas(cls, store_id: int) -> dict:
        with DatabaseConnection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT
                    SUM(CASE WHEN status = 'pending' THEN 1 ELSE 0 END) AS pending,
                    SUM(CASE WHEN status = 'success' THEN 1 ELSE 0 END) AS success,
                    SUM(CASE WHEN status = 'failed' THEN 1 ELSE 0 END) AS failed,
                    SUM(CASE WHEN status = 'dead_letter' THEN 1 ELSE 0 END) AS dead_letter,
                    COALESCE(SUM(coalesced_count), 0) AS total_coalesced
                FROM sync_jobs
                WHERE store_id = ?
                """,
                (store_id,),
            )
            r = cursor.fetchone()
            return {
                "pending": int(r["pending"] or 0) if r else 0,
                "success": int(r["success"] or 0) if r else 0,
                "failed": int(r["failed"] or 0) if r else 0,
                "dead_letter": int(r["dead_letter"] or 0) if r else 0,
                "total_coalesced": int(r["total_coalesced"] or 0) if r else 0,
            }


class SyncLog:
    @classmethod
    def registrar(
        cls,
        store_id: int,
        channel: str,
        event_type: str,
        status: str,
        message: str,
        direction: str = "outbound",
        job_id: int = None,
        variant_id: int = None,
        payload_summary: str = None,
        latency_ms: int = 0,
        cursor=None,
    ):
        agora = utc_now_str()
        st = status if status in ("success", "error", "warning", "skipped") else "success"
        dir_ok = direction if direction in ("inbound", "outbound", "internal") else "outbound"

        def _exec(c):
            c.execute(
                """
                INSERT INTO sync_logs (
                    store_id, job_id, variant_id, channel, event_type,
                    direction, status, message, payload_summary, latency_ms, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    store_id,
                    job_id,
                    variant_id,
                    channel,
                    event_type,
                    dir_ok,
                    st,
                    message,
                    payload_summary,
                    max(0, int(latency_ms or 0)),
                    agora,
                ),
            )

        if cursor:
            _exec(cursor)
            return
        with DatabaseConnection(immediate=True) as conn:
            _exec(conn.cursor())

    @classmethod
    def listar_por_loja(cls, store_id: int, channel: str = None, status: str = None, limite: int = 60) -> list:
        with DatabaseConnection() as conn:
            cursor = conn.cursor()
            sql = """
                SELECT sl.*, pv.sku
                FROM sync_logs sl
                LEFT JOIN product_variants pv ON sl.variant_id = pv.id
                WHERE sl.store_id = ?
            """
            params = [store_id]
            if channel and channel in VALID_CHANNEL_MAP:
                sql += " AND sl.channel = ?"
                params.append(channel)
            if status in ("success", "error", "warning", "skipped"):
                sql += " AND sl.status = ?"
                params.append(status)
            sql += " ORDER BY sl.id DESC LIMIT ?"
            params.append(limite)
            cursor.execute(sql, tuple(params))
            return [dict(r) for r in cursor.fetchall()]
