import secrets
from app.database import DatabaseConnection
from app.utils.helpers import utc_now_str

COLUNAS_CANAIS_VALIDAS = frozenset({
    "aliexpress_seller_id",
    "amazon_seller_id",
    "ml_user_id",
    "shein_seller_id",
    "shopee_shop_id",
    "tiktok_shop_id",
})


class Store:
    def __init__(
        self,
        name: str,
        document: str = None,
        phone: str = None,
        address: str = None,
        shopee_shop_id: str = None,
        ml_user_id: str = None,
        tiktok_shop_id: str = None,
        aliexpress_seller_id: str = None,
        amazon_seller_id: str = None,
        shein_seller_id: str = None,
        webhook_secret: str = None,
        logo_url: str = None,
        id: int = None,
        created_at: str = None,
    ):
        self.id = id
        self.name = name.strip() if name else ""
        self.document = document.strip() if document else ""
        self.phone = phone.strip() if phone else ""
        self.address = address.strip() if address else ""
        self.shopee_shop_id = shopee_shop_id.strip() if shopee_shop_id else ""
        self.ml_user_id = ml_user_id.strip() if ml_user_id else ""
        self.tiktok_shop_id = tiktok_shop_id.strip() if tiktok_shop_id else ""
        self.aliexpress_seller_id = aliexpress_seller_id.strip() if aliexpress_seller_id else ""
        self.amazon_seller_id = amazon_seller_id.strip() if amazon_seller_id else ""
        self.shein_seller_id = shein_seller_id.strip() if shein_seller_id else ""
        self.webhook_secret = (
            webhook_secret.strip()
            if webhook_secret and webhook_secret.strip()
            else secrets.token_urlsafe(24)
        )
        self.logo_url = logo_url
        self.created_at = created_at or utc_now_str()

    def salvar(self, cursor=None):
        def _executar(c):
            if self.id is None:
                query = """
                    INSERT INTO stores (
                        name, document, phone, address,
                        shopee_shop_id, ml_user_id, tiktok_shop_id,
                        aliexpress_seller_id, amazon_seller_id, shein_seller_id,
                        webhook_secret, logo_url, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """
                c.execute(
                    query,
                    (
                        self.name,
                        self.document,
                        self.phone,
                        self.address,
                        self.shopee_shop_id,
                        self.ml_user_id,
                        self.tiktok_shop_id,
                        self.aliexpress_seller_id,
                        self.amazon_seller_id,
                        self.shein_seller_id,
                        self.webhook_secret,
                        self.logo_url,
                        self.created_at,
                    ),
                )
                self.id = c.lastrowid
            else:
                query = """
                    UPDATE stores
                    SET name = ?, document = ?, phone = ?, address = ?,
                        shopee_shop_id = ?, ml_user_id = ?, tiktok_shop_id = ?,
                        aliexpress_seller_id = ?, amazon_seller_id = ?, shein_seller_id = ?,
                        webhook_secret = ?, logo_url = ?
                    WHERE id = ?
                """
                c.execute(
                    query,
                    (
                        self.name,
                        self.document,
                        self.phone,
                        self.address,
                        self.shopee_shop_id,
                        self.ml_user_id,
                        self.tiktok_shop_id,
                        self.aliexpress_seller_id,
                        self.amazon_seller_id,
                        self.shein_seller_id,
                        self.webhook_secret,
                        self.logo_url,
                        self.id,
                    ),
                )

        if cursor:
            _executar(cursor)
        else:
            with DatabaseConnection() as conn:
                _executar(conn.cursor())
        return self

    @classmethod
    def buscar_por_id(cls, store_id: int):
        with DatabaseConnection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM stores WHERE id = ?", (store_id,))
            row = cursor.fetchone()
            if row:
                keys = row.keys()
                return cls(
                    id=row["id"],
                    name=row["name"],
                    document=row["document"],
                    phone=row["phone"],
                    address=row["address"],
                    shopee_shop_id=row["shopee_shop_id"] if "shopee_shop_id" in keys else "",
                    ml_user_id=row["ml_user_id"] if "ml_user_id" in keys else "",
                    tiktok_shop_id=row["tiktok_shop_id"] if "tiktok_shop_id" in keys else "",
                    aliexpress_seller_id=row["aliexpress_seller_id"] if "aliexpress_seller_id" in keys else "",
                    amazon_seller_id=row["amazon_seller_id"] if "amazon_seller_id" in keys else "",
                    shein_seller_id=row["shein_seller_id"] if "shein_seller_id" in keys else "",
                    webhook_secret=row["webhook_secret"] if "webhook_secret" in keys else None,
                    logo_url=row["logo_url"],
                    created_at=row["created_at"],
                )
        return None

    @classmethod
    def canal_id_em_uso(cls, coluna: str, valor: str, exclude_store_id: int = None) -> bool:
        if coluna not in COLUNAS_CANAIS_VALIDAS or not valor or not valor.strip():
            return False
        valor_limpo = valor.strip()
        sql = f"SELECT id FROM stores WHERE LOWER(TRIM({coluna})) = LOWER(?)"
        params = [valor_limpo]
        if exclude_store_id is not None:
            sql += " AND id != ?"
            params.append(exclude_store_id)
        with DatabaseConnection() as conn:
            cursor = conn.cursor()
            cursor.execute(sql, tuple(params))
            if cursor.fetchone() is not None:
                return True

            from app.models.channel_connection_model import STORE_COLUMN_BY_CHANNEL
            col_to_ch = {col: ch for ch, col in STORE_COLUMN_BY_CHANNEL.items()}
            canal = col_to_ch.get(coluna)
            if canal:
                sql_cc = "SELECT store_id FROM channel_connections WHERE channel = ? AND LOWER(TRIM(seller_external_id)) = LOWER(?)"
                params_cc = [canal, valor_limpo]
                if exclude_store_id is not None:
                    sql_cc += " AND store_id != ?"
                    params_cc.append(exclude_store_id)
                cursor.execute(sql_cc, tuple(params_cc))
                return cursor.fetchone() is not None
            return False

    @classmethod
    def regenerar_webhook_secret(cls, store_id: int) -> str:
        novo_segredo = secrets.token_urlsafe(24)
        with DatabaseConnection(immediate=True) as conn:
            cursor = conn.cursor()
            cursor.execute(
                "UPDATE stores SET webhook_secret = ? WHERE id = ?",
                (novo_segredo, store_id),
            )
        return novo_segredo
