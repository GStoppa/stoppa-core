from app.database import DatabaseConnection
from app.models.channel_connection_model import ORDERED_CHANNELS, VALID_CHANNEL_MAP
from app.utils.helpers import escapar_like, utc_now_str

CHANNEL_ITEM_PREFIX = {
    "aliexpress": "ALI-ITEM",
    "amazon": "ASIN",
    "mercadolivre": "MLB",
    "shein": "SHN-SKU",
    "shopee": "SHP-ITEM",
    "tiktok": "TTS-PROD",
}


class ChannelListing:
    def __init__(
        self,
        store_id: int,
        variant_id: int,
        channel: str,
        external_item_id: str,
        external_variation_id: str = None,
        external_sku: str = None,
        price_override: float = None,
        stock_buffer: int = 0,
        is_active: int = 1,
        sync_status: str = "pending",
        last_pushed_stock: int = None,
        remote_stock_snapshot: int = None,
        drift_detected: int = 0,
        last_synced_at: str = None,
        last_error: str = None,
        id: int = None,
        created_at: str = None,
        updated_at: str = None,
        sku: str = None,
        variant_name: str = None,
        product_name: str = None,
        physical_stock: int = None,
        base_price: float = None,
        product_active: int = 1,
    ):
        self.id = id
        self.store_id = int(store_id)
        self.variant_id = int(variant_id)
        self.channel = (channel or "").strip().lower()
        self.external_item_id = (external_item_id or "").strip()
        self.external_variation_id = external_variation_id.strip() if external_variation_id else None
        self.external_sku = external_sku.strip().upper() if external_sku else None
        self.price_override = round(float(price_override), 2) if price_override is not None else None
        self.stock_buffer = max(0, int(stock_buffer or 0))
        self.is_active = 1 if int(is_active if is_active is not None else 1) else 0
        self.product_active = 1 if int(product_active if product_active is not None else 1) else 0
        self.sync_status = sync_status or "pending"
        self.last_pushed_stock = int(last_pushed_stock) if last_pushed_stock is not None else None
        self.remote_stock_snapshot = int(remote_stock_snapshot) if remote_stock_snapshot is not None else None
        self.drift_detected = 1 if int(drift_detected or 0) else 0
        self.last_synced_at = last_synced_at
        self.last_error = last_error
        agora = utc_now_str()
        self.created_at = created_at or agora
        self.updated_at = updated_at or agora

        self.sku = sku
        self.variant_name = variant_name
        self.product_name = product_name
        self.physical_stock = int(physical_stock) if physical_stock is not None else 0
        self.base_price = float(base_price) if base_price is not None else 0.0

    @property
    def channel_label(self) -> str:
        return VALID_CHANNEL_MAP.get(self.channel, self.channel)

    @staticmethod
    def calcular_saldo_efetivo(stock_quantity: int, stock_buffer: int = 0, is_active: int = 1) -> int:
        if not is_active:
            return 0
        return max(0, int(stock_quantity or 0) - max(0, int(stock_buffer or 0)))

    @property
    def effective_stock(self) -> int:
        ativo_efetivo = 1 if (self.is_active and self.product_active) else 0
        return self.calcular_saldo_efetivo(self.physical_stock, self.stock_buffer, ativo_efetivo)

    @property
    def effective_price(self) -> float:
        if self.price_override is not None and self.price_override >= 0:
            return round(self.price_override, 2)
        return round(self.base_price, 2)

    @classmethod
    def _from_row(cls, row):
        keys = row.keys()
        return cls(
            id=row["id"],
            store_id=row["store_id"],
            variant_id=row["variant_id"],
            channel=row["channel"],
            external_item_id=row["external_item_id"],
            external_variation_id=row["external_variation_id"],
            external_sku=row["external_sku"],
            price_override=row["price_override"],
            stock_buffer=row["stock_buffer"],
            is_active=row["is_active"],
            sync_status=row["sync_status"],
            last_pushed_stock=row["last_pushed_stock"],
            remote_stock_snapshot=row["remote_stock_snapshot"],
            drift_detected=row["drift_detected"],
            last_synced_at=row["last_synced_at"],
            last_error=row["last_error"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            sku=row["sku"] if "sku" in keys else None,
            variant_name=row["variant_name"] if "variant_name" in keys else None,
            product_name=row["product_name"] if "product_name" in keys else None,
            physical_stock=row["physical_stock"] if "physical_stock" in keys else None,
            base_price=row["base_price"] if "base_price" in keys else None,
            product_active=row["product_active"] if "product_active" in keys else 1,
        )

    @classmethod
    def buscar_por_id(cls, listing_id: int, store_id: int, cursor=None):
        def _exec(c):
            c.execute(
                """
                SELECT cl.*, pv.sku, pv.variant_name, pv.stock_quantity AS physical_stock,
                       pv.price AS base_price, p.name AS product_name, p.is_active AS product_active
                FROM channel_listings cl
                JOIN product_variants pv ON cl.variant_id = pv.id
                JOIN products p ON pv.product_id = p.id
                WHERE cl.id = ? AND cl.store_id = ? AND p.store_id = ?
                """,
                (listing_id, store_id, store_id),
            )
            row = c.fetchone()
            return cls._from_row(row) if row else None

        if cursor:
            return _exec(cursor)
        with DatabaseConnection() as conn:
            return _exec(conn.cursor())

    @classmethod
    def vincular_ou_atualizar(
        cls,
        store_id: int,
        variant_id: int,
        channel: str,
        external_item_id: str,
        external_variation_id: str = None,
        external_sku: str = None,
        price_override: float = None,
        stock_buffer: int = 0,
        is_active: bool = True,
        cursor=None,
    ):
        canal = (channel or "").strip().lower()
        if canal not in VALID_CHANNEL_MAP:
            raise ValueError(f"Canal '{channel}' inválido.")
        ext_item = (external_item_id or "").strip()
        if not ext_item:
            raise ValueError("O ID do anúncio externo é obrigatório para vincular o SKU.")

        buffer_int = max(0, int(stock_buffer or 0))
        preco_ov = round(float(price_override), 2) if price_override is not None and str(price_override) != "" else None
        agora = utc_now_str()

        def _exec(c):
            c.execute(
                """
                SELECT pv.id, pv.sku, pv.stock_quantity
                FROM product_variants pv
                JOIN products p ON pv.product_id = p.id
                WHERE pv.id = ? AND p.store_id = ?
                """,
                (variant_id, store_id),
            )
            v_row = c.fetchone()
            if not v_row:
                raise ValueError("Variante não encontrada nesta loja.")

            ext_sku = (external_sku or "").strip().upper() or v_row["sku"]
            ext_var_id = external_variation_id.strip() if external_variation_id else None
            ativo_int = 1 if is_active else 0

            # Impede vincular duas variantes distintas ao mesmo anúncio externo no mesmo canal
            c.execute(
                """
                SELECT id FROM channel_listings
                WHERE store_id = ? AND channel = ? AND external_item_id = ?
                  AND COALESCE(external_variation_id, '') = COALESCE(?, '')
                  AND variant_id != ?
                """,
                (store_id, canal, ext_item, ext_var_id, variant_id),
            )
            if c.fetchone():
                raise ValueError(
                    f"O anúncio externo '{ext_item}' já está vinculado a outra variante em {VALID_CHANNEL_MAP[canal]}."
                )

            c.execute(
                """
                SELECT id, remote_stock_snapshot FROM channel_listings
                WHERE store_id = ? AND variant_id = ? AND channel = ?
                """,
                (store_id, variant_id, canal),
            )
            existente = c.fetchone()

            if existente:
                c.execute(
                    """
                    UPDATE channel_listings SET
                        external_item_id = ?,
                        external_variation_id = ?,
                        external_sku = ?,
                        price_override = ?,
                        stock_buffer = ?,
                        is_active = ?,
                        sync_status = CASE WHEN ? = 0 THEN 'paused' ELSE 'pending' END,
                        updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        ext_item,
                        ext_var_id,
                        ext_sku,
                        preco_ov,
                        buffer_int,
                        ativo_int,
                        ativo_int,
                        agora,
                        existente["id"],
                    ),
                )
                listing_id = existente["id"]
            else:
                c.execute(
                    """
                    INSERT INTO channel_listings (
                        store_id, variant_id, channel, external_item_id, external_variation_id,
                        external_sku, price_override, stock_buffer, is_active, sync_status,
                        remote_stock_snapshot, drift_detected, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, 0, ?, ?)
                    """,
                    (
                        store_id,
                        variant_id,
                        canal,
                        ext_item,
                        ext_var_id,
                        ext_sku,
                        preco_ov,
                        buffer_int,
                        ativo_int,
                        "pending" if ativo_int else "paused",
                        agora,
                        agora,
                    ),
                )
                listing_id = c.lastrowid

            return cls.buscar_por_id(listing_id, store_id, cursor=c)

        if cursor:
            return _exec(cursor)

        with DatabaseConnection(immediate=True) as conn:
            return _exec(conn.cursor())

    @classmethod
    def desvincular(cls, listing_id: int, store_id: int) -> bool:
        with DatabaseConnection(immediate=True) as conn:
            cursor = conn.cursor()
            cursor.execute(
                "DELETE FROM channel_listings WHERE id = ? AND store_id = ?",
                (listing_id, store_id),
            )
            return cursor.rowcount > 0

    @classmethod
    def listar_por_loja(
        cls,
        store_id: int,
        channel: str = None,
        apenas_divergentes: bool = False,
        busca: str = None,
        cursor=None,
    ) -> list:
        def _exec(c):
            sql = """
                SELECT cl.*, pv.sku, pv.variant_name, pv.stock_quantity AS physical_stock,
                       pv.price AS base_price, p.name AS product_name, p.is_active AS product_active
                FROM channel_listings cl
                JOIN product_variants pv ON cl.variant_id = pv.id
                JOIN products p ON pv.product_id = p.id
                WHERE cl.store_id = ? AND p.store_id = ?
            """
            params = [store_id, store_id]

            if channel and channel in VALID_CHANNEL_MAP:
                sql += " AND cl.channel = ?"
                params.append(channel)

            if apenas_divergentes:
                sql += " AND cl.drift_detected = 1"

            if busca:
                termo = f"%{escapar_like(busca.strip())}%"
                sql += """
                    AND (
                        pv.sku LIKE ? ESCAPE '\\'
                        OR p.name LIKE ? ESCAPE '\\'
                        OR cl.external_item_id LIKE ? ESCAPE '\\'
                        OR cl.external_sku LIKE ? ESCAPE '\\'
                    )
                """
                params.extend([termo, termo, termo, termo])

            sql += " ORDER BY p.name ASC, pv.sku ASC, cl.channel ASC"
            c.execute(sql, tuple(params))
            return [cls._from_row(r) for r in c.fetchall()]

        if cursor:
            return _exec(cursor)
        with DatabaseConnection() as conn:
            return _exec(conn.cursor())

    @classmethod
    def listar_ativos_por_variante(cls, store_id: int, variant_id: int, cursor=None) -> list:
        def _exec(c):
            c.execute(
                """
                SELECT cl.*, pv.sku, pv.variant_name, pv.stock_quantity AS physical_stock,
                       pv.price AS base_price, p.name AS product_name, p.is_active AS product_active
                FROM channel_listings cl
                JOIN product_variants pv ON cl.variant_id = pv.id
                JOIN products p ON pv.product_id = p.id
                WHERE cl.store_id = ? AND cl.variant_id = ? AND cl.is_active = 1
                """,
                (store_id, variant_id),
            )
            return [cls._from_row(r) for r in c.fetchall()]

        if cursor:
            return _exec(cursor)
        with DatabaseConnection() as conn:
            return _exec(conn.cursor())

    @classmethod
    def auto_vincular_por_sku(cls, store_id: int, channels: list = None) -> int:
        """
        Cria vínculos automáticos por SKU como 'pending', enfileira os jobs reais de estoque
        e dispara o SyncEngine para validar e sincronizar via conectores dos canais conectados.
        """
        from app.models.sync_job_model import SyncJob

        with DatabaseConnection(immediate=True) as conn:
            cursor = conn.cursor()
            if channels:
                lista_canais = [channels] if isinstance(channels, str) else list(channels)
                canais_alvo = [ch for ch in lista_canais if ch in VALID_CHANNEL_MAP]
            else:
                cursor.execute(
                    "SELECT channel FROM channel_connections WHERE store_id = ? AND status = 'connected'",
                    (store_id,),
                )
                canais_alvo = [r["channel"] for r in cursor.fetchall()]

            if not canais_alvo:
                return 0

            cursor.execute(
                """
                SELECT pv.id, pv.sku, pv.stock_quantity
                FROM product_variants pv
                JOIN products p ON pv.product_id = p.id
                WHERE p.store_id = ? AND p.is_active = 1
                ORDER BY pv.id ASC
                """,
                (store_id,),
            )
            variantes = cursor.fetchall()

            cursor.execute(
                "SELECT variant_id, channel FROM channel_listings WHERE store_id = ?",
                (store_id,),
            )
            existentes = {(r["variant_id"], r["channel"]) for r in cursor.fetchall()}

            criados = 0
            agora = utc_now_str()
            for v in variantes:
                for ch in canais_alvo:
                    if (v["id"], ch) in existentes:
                        continue
                    prefix = CHANNEL_ITEM_PREFIX.get(ch, "EXT")
                    ext_item_id = f"{prefix}-{v['id']:04d}"
                    saldo = int(v["stock_quantity"] or 0)
                    cursor.execute(
                        """
                        INSERT INTO channel_listings (
                            store_id, variant_id, channel, external_item_id, external_sku,
                            stock_buffer, is_active, sync_status, last_pushed_stock,
                            remote_stock_snapshot, drift_detected, last_synced_at, created_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, 0, 1, 'pending', NULL, NULL, 0, NULL, ?, ?)
                        """,
                        (
                            store_id,
                            v["id"],
                            ch,
                            ext_item_id,
                            v["sku"],
                            agora,
                            agora,
                        ),
                    )
                    listing_id = cursor.lastrowid
                    SyncJob.enfileirar_ou_coalescer(
                        store_id=store_id,
                        variant_id=v["id"],
                        channel=ch,
                        job_type="stock_push",
                        listing_id=listing_id,
                        target_stock=saldo,
                        trigger_source="auto_match",
                        cursor=cursor,
                    )
                    criados += 1

        if criados > 0:
            from app.services.sync_engine import SyncEngine
            SyncEngine.disparar_se_auto(store_id)
        return criados

    @classmethod
    def simular_divergencia_remota(cls, listing_id: int, store_id: int, novo_saldo_remoto: int) -> bool:
        """
        Altera apenas o remote_stock_snapshot no ambiente Sandbox para simular edição externa
        feita diretamente no painel do marketplace antes da reconciliação.
        """
        remoto = max(0, int(novo_saldo_remoto))
        agora = utc_now_str()
        with DatabaseConnection(immediate=True) as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                UPDATE channel_listings
                SET remote_stock_snapshot = ?, updated_at = ?
                WHERE id = ? AND store_id = ?
                """,
                (remoto, agora, listing_id, store_id),
            )
            return cursor.rowcount > 0

    @classmethod
    def resolver_variante_por_canal(
        cls,
        store_id: int,
        channel: str,
        external_sku: str = None,
        external_item_id: str = None,
        cursor=None,
    ):
        """
        Localiza a variante interna correspondente a um external_sku ou external_item_id
        cadastrado em channel_listings para o canal de origem do webhook.
        """
        canal = (channel or "").strip().lower()
        ext_sku = (external_sku or "").strip().upper()
        ext_item = (external_item_id or "").strip()
        if not ext_sku and not ext_item:
            return None

        def _exec(c):
            if ext_sku:
                c.execute(
                    """
                    SELECT pv.*, p.name AS product_name, p.is_active
                    FROM channel_listings cl
                    JOIN product_variants pv ON cl.variant_id = pv.id
                    JOIN products p ON pv.product_id = p.id
                    WHERE cl.store_id = ? AND cl.channel = ? AND UPPER(cl.external_sku) = ?
                    LIMIT 1
                    """,
                    (store_id, canal, ext_sku),
                )
                row = c.fetchone()
                if row:
                    return row

            if ext_item:
                c.execute(
                    """
                    SELECT pv.*, p.name AS product_name, p.is_active
                    FROM channel_listings cl
                    JOIN product_variants pv ON cl.variant_id = pv.id
                    JOIN products p ON pv.product_id = p.id
                    WHERE cl.store_id = ? AND cl.channel = ? AND cl.external_item_id = ?
                    LIMIT 1
                    """,
                    (store_id, canal, ext_item),
                )
                return c.fetchone()
            return None

        if cursor:
            return _exec(cursor)
        with DatabaseConnection() as conn:
            return _exec(conn.cursor())

    @classmethod
    def listar_variantes_catalogo(cls, store_id: int) -> list:
        with DatabaseConnection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT pv.id, pv.sku, pv.variant_name, pv.stock_quantity, pv.price, p.name AS product_name
                FROM product_variants pv
                JOIN products p ON pv.product_id = p.id
                WHERE p.store_id = ? AND p.is_active = 1
                ORDER BY p.name ASC, pv.sku ASC
                """,
                (store_id,),
            )
            return [dict(r) for r in cursor.fetchall()]

    @classmethod
    def resumo_por_canal(cls, store_id: int) -> dict:
        resumo = {
            code: {"total": 0, "synced": 0, "drifted": 0, "errors": 0}
            for code, _ in ORDERED_CHANNELS
        }
        with DatabaseConnection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT channel,
                       COUNT(*) AS total,
                       SUM(CASE WHEN sync_status = 'synced' THEN 1 ELSE 0 END) AS synced,
                       SUM(CASE WHEN drift_detected = 1 THEN 1 ELSE 0 END) AS drifted,
                       SUM(CASE WHEN sync_status = 'error' THEN 1 ELSE 0 END) AS errors
                FROM channel_listings
                WHERE store_id = ?
                GROUP BY channel
                """,
                (store_id,),
            )
            for r in cursor.fetchall():
                ch = r["channel"]
                if ch in resumo:
                    resumo[ch] = {
                        "total": int(r["total"] or 0),
                        "synced": int(r["synced"] or 0),
                        "drifted": int(r["drifted"] or 0),
                        "errors": int(r["errors"] or 0),
                    }
        return resumo
