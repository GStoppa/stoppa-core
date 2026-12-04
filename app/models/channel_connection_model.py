from app.database import DatabaseConnection
from app.utils.crypto import encrypt_secret, decrypt_secret, mask_secret, VaultDecryptionError
from app.utils.helpers import utc_now_str

ORDERED_CHANNELS = (
    ("aliexpress", "AliExpress"),
    ("amazon", "Amazon"),
    ("mercadolivre", "Mercado Livre"),
    ("shein", "Shein"),
    ("shopee", "Shopee"),
    ("tiktok", "TikTok Shop"),
)

VALID_CHANNEL_MAP = dict(ORDERED_CHANNELS)

STORE_COLUMN_BY_CHANNEL = {
    "aliexpress": "aliexpress_seller_id",
    "amazon": "amazon_seller_id",
    "mercadolivre": "ml_user_id",
    "shein": "shein_seller_id",
    "shopee": "shopee_shop_id",
    "tiktok": "tiktok_shop_id",
}

VALID_MODES = ("sandbox", "live")
VALID_CONN_STATUSES = ("disconnected", "connected", "error", "token_expired")


class ChannelConnection:
    def __init__(
        self,
        store_id: int,
        channel: str,
        mode: str = "sandbox",
        status: str = "disconnected",
        seller_external_id: str = None,
        encrypted_access_token: str = None,
        encrypted_refresh_token: str = None,
        encrypted_api_secret: str = None,
        token_expires_at: str = None,
        auto_sync_stock: int = 1,
        sandbox_fail_rate: float = 0.0,
        sandbox_latency_ms: int = 45,
        last_sync_at: str = None,
        last_reconciled_at: str = None,
        last_error: str = None,
        id: int = None,
        created_at: str = None,
        updated_at: str = None,
    ):
        self.id = id
        self.store_id = int(store_id)
        self.channel = (channel or "").strip().lower()
        self.mode = mode if mode in VALID_MODES else "sandbox"
        self.status = status if status in VALID_CONN_STATUSES else "disconnected"
        self.seller_external_id = seller_external_id.strip() if seller_external_id else ""
        self.encrypted_access_token = encrypted_access_token or ""
        self.encrypted_refresh_token = encrypted_refresh_token or ""
        self.encrypted_api_secret = encrypted_api_secret or ""
        self.token_expires_at = token_expires_at
        self.auto_sync_stock = 1 if int(auto_sync_stock or 0) else 0
        self.sandbox_fail_rate = max(0.0, min(1.0, float(sandbox_fail_rate or 0.0)))
        self.sandbox_latency_ms = max(0, min(5000, int(sandbox_latency_ms if sandbox_latency_ms is not None else 45)))
        self.last_sync_at = last_sync_at
        self.last_reconciled_at = last_reconciled_at
        self.last_error = last_error
        agora = utc_now_str()
        self.created_at = created_at or agora
        self.updated_at = updated_at or agora

    @property
    def channel_label(self) -> str:
        return VALID_CHANNEL_MAP.get(self.channel, self.channel)

    @property
    def is_connected(self) -> bool:
        return self.status == "connected"

    def get_access_token(self) -> str:
        if not self.encrypted_access_token:
            return ""
        return decrypt_secret(self.encrypted_access_token)

    def get_refresh_token(self) -> str:
        if not self.encrypted_refresh_token:
            return ""
        return decrypt_secret(self.encrypted_refresh_token)

    def get_api_secret(self) -> str:
        if not self.encrypted_api_secret:
            return ""
        return decrypt_secret(self.encrypted_api_secret)

    @property
    def masked_access_token(self) -> str:
        try:
            return mask_secret(self.get_access_token())
        except VaultDecryptionError:
            return "••••••••erro"

    @property
    def masked_api_secret(self) -> str:
        try:
            return mask_secret(self.get_api_secret())
        except VaultDecryptionError:
            return "••••••••erro"

    @classmethod
    def _from_row(cls, row):
        return cls(
            id=row["id"],
            store_id=row["store_id"],
            channel=row["channel"],
            mode=row["mode"],
            status=row["status"],
            seller_external_id=row["seller_external_id"],
            encrypted_access_token=row["encrypted_access_token"],
            encrypted_refresh_token=row["encrypted_refresh_token"],
            encrypted_api_secret=row["encrypted_api_secret"],
            token_expires_at=row["token_expires_at"],
            auto_sync_stock=row["auto_sync_stock"],
            sandbox_fail_rate=row["sandbox_fail_rate"],
            sandbox_latency_ms=row["sandbox_latency_ms"],
            last_sync_at=row["last_sync_at"],
            last_reconciled_at=row["last_reconciled_at"],
            last_error=row["last_error"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    @classmethod
    def garantir_conexoes_padrao(cls, store_id: int, cursor=None):
        """
        Garante que a loja possua os 6 registros de canal em channel_connections,
        herdando eventuais IDs de seller já preenchidos na tabela stores.
        """
        def _exec(c):
            c.execute("SELECT * FROM stores WHERE id = ?", (store_id,))
            store_row = c.fetchone()
            if not store_row:
                return

            c.execute("SELECT channel FROM channel_connections WHERE store_id = ?", (store_id,))
            existentes = {r["channel"] for r in c.fetchall()}
            agora = utc_now_str()

            for code, _ in ORDERED_CHANNELS:
                if code in existentes:
                    continue
                col_store = STORE_COLUMN_BY_CHANNEL[code]
                seller_val = (store_row[col_store] or "").strip() if col_store in store_row.keys() else ""
                status_inicial = "connected" if seller_val else "disconnected"
                c.execute(
                    """
                    INSERT OR IGNORE INTO channel_connections (
                        store_id, channel, mode, status, seller_external_id,
                        auto_sync_stock, sandbox_fail_rate, sandbox_latency_ms,
                        created_at, updated_at
                    ) VALUES (?, ?, 'sandbox', ?, ?, 1, 0.0, 45, ?, ?)
                    """,
                    (store_id, code, status_inicial, seller_val or None, agora, agora),
                )

        if cursor:
            _exec(cursor)
            return

        with DatabaseConnection(immediate=True) as conn:
            _exec(conn.cursor())

    @classmethod
    def listar_por_loja(cls, store_id: int) -> list:
        cls.garantir_conexoes_padrao(store_id)
        with DatabaseConnection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT * FROM channel_connections WHERE store_id = ?",
                (store_id,),
            )
            by_channel = {r["channel"]: cls._from_row(r) for r in cursor.fetchall()}
            return [by_channel[code] for code, _ in ORDERED_CHANNELS if code in by_channel]

    @classmethod
    def buscar_por_canal(cls, store_id: int, channel: str, cursor=None):
        canal = (channel or "").strip().lower()
        if canal not in VALID_CHANNEL_MAP:
            return None

        if cursor:
            cls.garantir_conexoes_padrao(store_id, cursor=cursor)
            cursor.execute(
                "SELECT * FROM channel_connections WHERE store_id = ? AND channel = ?",
                (store_id, canal),
            )
            row = cursor.fetchone()
            return cls._from_row(row) if row else None

        # Garante registros em transação IMMEDIATE separada antes da leitura (evita upgrade de lock DEFERRED -> SQLITE_BUSY)
        cls.garantir_conexoes_padrao(store_id)
        with DatabaseConnection() as conn:
            c = conn.cursor()
            c.execute(
                "SELECT * FROM channel_connections WHERE store_id = ? AND channel = ?",
                (store_id, canal),
            )
            row = c.fetchone()
            return cls._from_row(row) if row else None

    @classmethod
    def sincronizar_da_loja(cls, store_id: int, canais_por_coluna: dict, cursor=None):
        """
        Sincroniza bidirecionalmente os Seller/Shop IDs salvos em /store/settings
        para a tabela channel_connections dentro da mesma transação.
        """
        agora = utc_now_str()
        col_to_channel = {col: ch for ch, col in STORE_COLUMN_BY_CHANNEL.items()}

        def _exec(c):
            cls.garantir_conexoes_padrao(store_id, cursor=c)
            for col, valor in canais_por_coluna.items():
                canal = col_to_channel.get(col)
                if not canal:
                    continue
                seller_limpo = (valor or "").strip()
                c.execute(
                    "SELECT status FROM channel_connections WHERE store_id = ? AND channel = ?",
                    (store_id, canal),
                )
                row = c.fetchone()
                status_atual = row["status"] if row else "disconnected"
                if not seller_limpo:
                    novo_status = "disconnected"
                elif status_atual == "disconnected":
                    novo_status = "connected"
                else:
                    novo_status = status_atual

                c.execute(
                    """
                    UPDATE channel_connections
                    SET seller_external_id = ?, status = ?, updated_at = ?
                    WHERE store_id = ? AND channel = ?
                    """,
                    (seller_limpo or None, novo_status, agora, store_id, canal),
                )

        if cursor:
            _exec(cursor)
            return
        with DatabaseConnection(immediate=True) as conn:
            _exec(conn.cursor())

    @classmethod
    def salvar_configuracao(
        cls,
        store_id: int,
        channel: str,
        mode: str = "sandbox",
        status: str = None,
        seller_external_id: str = None,
        access_token: str = None,
        refresh_token: str = None,
        api_secret: str = None,
        auto_sync_stock: bool = True,
        sandbox_fail_rate: float = 0.0,
        sandbox_latency_ms: int = 45,
        allow_credentials: bool = True,
    ):
        canal = (channel or "").strip().lower()
        if canal not in VALID_CHANNEL_MAP:
            raise ValueError(f"Canal '{channel}' inválido.")
        modo = mode if mode in VALID_MODES else "sandbox"
        taxa_falha = max(0.0, min(1.0, float(sandbox_fail_rate or 0.0)))
        latencia = max(0, min(5000, int(sandbox_latency_ms if sandbox_latency_ms is not None else 45)))
        agora = utc_now_str()

        with DatabaseConnection(immediate=True) as conn:
            cursor = conn.cursor()
            atual = cls.buscar_por_canal(store_id, canal, cursor=cursor)
            col_store = STORE_COLUMN_BY_CHANNEL[canal]

            if allow_credentials:
                seller_limpo = (
                    seller_external_id.strip()
                    if seller_external_id is not None
                    else (atual.seller_external_id if atual else "")
                )

                # Validação estrita de unicidade multi-tenant (case-insensitive) em stores e channel_connections
                if seller_limpo:
                    cursor.execute(
                        f"SELECT id FROM stores WHERE LOWER(TRIM({col_store})) = LOWER(?) AND id != ?",
                        (seller_limpo, store_id),
                    )
                    conflito_store = cursor.fetchone()
                    cursor.execute(
                        """
                        SELECT store_id FROM channel_connections
                        WHERE channel = ? AND LOWER(TRIM(seller_external_id)) = LOWER(?) AND store_id != ?
                        """,
                        (canal, seller_limpo, store_id),
                    )
                    conflito_conn = cursor.fetchone()
                    if conflito_store or conflito_conn:
                        raise ValueError(
                            f"O identificador '{seller_limpo}' de {VALID_CHANNEL_MAP[canal]} já está vinculado a outra loja cadastrada."
                        )

                enc_access = atual.encrypted_access_token if atual else ""
                if access_token is not None and access_token.strip() != "":
                    enc_access = encrypt_secret(access_token.strip())

                enc_refresh = atual.encrypted_refresh_token if atual else ""
                if refresh_token is not None and refresh_token.strip() != "":
                    enc_refresh = encrypt_secret(refresh_token.strip())

                enc_secret = atual.encrypted_api_secret if atual else ""
                if api_secret is not None and api_secret.strip() != "":
                    enc_secret = encrypt_secret(api_secret.strip())
            else:
                seller_limpo = atual.seller_external_id if atual else ""
                enc_access = atual.encrypted_access_token if atual else ""
                enc_refresh = atual.encrypted_refresh_token if atual else ""
                enc_secret = atual.encrypted_api_secret if atual else ""

            novo_status = status if status in VALID_CONN_STATUSES else (atual.status if atual else "disconnected")

            cursor.execute(
                """
                UPDATE channel_connections SET
                    mode = ?,
                    status = ?,
                    seller_external_id = ?,
                    encrypted_access_token = ?,
                    encrypted_refresh_token = ?,
                    encrypted_api_secret = ?,
                    auto_sync_stock = ?,
                    sandbox_fail_rate = ?,
                    sandbox_latency_ms = ?,
                    updated_at = ?
                WHERE store_id = ? AND channel = ?
                """,
                (
                    modo,
                    novo_status,
                    seller_limpo or None,
                    enc_access or None,
                    enc_refresh or None,
                    enc_secret or None,
                    1 if auto_sync_stock else 0,
                    taxa_falha,
                    latencia,
                    agora,
                    store_id,
                    canal,
                ),
            )

            if allow_credentials:
                cursor.execute(
                    f"UPDATE stores SET {col_store} = ? WHERE id = ?",
                    (seller_limpo or None, store_id),
                )

            return cls.buscar_por_canal(store_id, canal, cursor=cursor)

    @classmethod
    def registrar_resultado_conexao(
        cls,
        store_id: int,
        channel: str,
        sucesso: bool,
        mensagem_erro: str = None,
        cursor=None,
    ):
        agora = utc_now_str()
        novo_status = "connected" if sucesso else "error"

        def _exec(c):
            c.execute(
                """
                UPDATE channel_connections SET
                    status = ?,
                    last_error = ?,
                    last_sync_at = CASE WHEN ? = 1 THEN ? ELSE last_sync_at END,
                    updated_at = ?
                WHERE store_id = ? AND channel = ?
                """,
                (
                    novo_status,
                    None if sucesso else (mensagem_erro or "Falha de conexão"),
                    1 if sucesso else 0,
                    agora,
                    agora,
                    store_id,
                    channel,
                ),
            )

        if cursor:
            _exec(cursor)
            return
        with DatabaseConnection(immediate=True) as conn:
            _exec(conn.cursor())
