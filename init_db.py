import os
import secrets
import sqlite3
from werkzeug.security import generate_password_hash
from config import Config
from app.utils.helpers import CATEGORIAS_PADRAO, utc_now_str


def migrar_colunas_tabela(cursor, nome_tabela, colunas_necessarias):
    cursor.execute(f"PRAGMA table_info({nome_tabela});")
    colunas_existentes = {linha[1] for linha in cursor.fetchall()}

    for nome_coluna, definicao in colunas_necessarias.items():
        if nome_coluna not in colunas_existentes:
            try:
                cursor.execute(f"ALTER TABLE {nome_tabela} ADD COLUMN {nome_coluna} {definicao};")
                print(f"[MIGRAÇÃO] Coluna '{nome_coluna}' adicionada à tabela '{nome_tabela}'.")
            except sqlite3.OperationalError as e:
                print(f"[AVISO] Não foi possível adicionar '{nome_coluna}' em '{nome_tabela}': {e}")


def _criar_indice_unico_seguro(cursor, sql: str, descricao: str):
    try:
        cursor.execute(sql)
    except sqlite3.IntegrityError:
        print(f"[AVISO] Índice único '{descricao}' não pôde ser aplicado por registros duplicados pré-existentes.")


def inicializar_banco():
    db_path = Config.DATABASE
    pasta_db = os.path.dirname(db_path)
    if pasta_db and not os.path.exists(pasta_db):
        os.makedirs(pasta_db, exist_ok=True)

    conn = sqlite3.connect(db_path, timeout=15.0)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    try:
        cursor.execute("PRAGMA foreign_keys = ON;")
        cursor.execute("PRAGMA journal_mode = WAL;")

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS stores (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                document TEXT,
                phone TEXT,
                address TEXT,
                shopee_shop_id TEXT,
                ml_user_id TEXT,
                tiktok_shop_id TEXT,
                aliexpress_seller_id TEXT,
                amazon_seller_id TEXT,
                shein_seller_id TEXT,
                webhook_secret TEXT,
                logo_url TEXT,
                created_at TEXT NOT NULL
            );
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                store_id INTEGER NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
                name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'operator' CHECK(role IN ('owner', 'manager', 'operator')),
                created_at TEXT NOT NULL
            );
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS categories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                store_id INTEGER NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
                name TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                store_id INTEGER NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
                category_id INTEGER REFERENCES categories(id) ON DELETE SET NULL,
                name TEXT NOT NULL,
                description TEXT,
                weight_g REAL DEFAULT 0.0,
                length_cm REAL DEFAULT 0.0,
                width_cm REAL DEFAULT 0.0,
                height_cm REAL DEFAULT 0.0,
                is_active INTEGER DEFAULT 1 CHECK(is_active IN (0, 1)),
                created_at TEXT NOT NULL
            );
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS product_variants (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE,
                sku TEXT NOT NULL,
                barcode TEXT,
                variant_name TEXT NOT NULL DEFAULT 'Padrão',
                cost_price REAL NOT NULL DEFAULT 0.0,
                price REAL NOT NULL DEFAULT 0.0,
                stock_quantity INTEGER NOT NULL DEFAULT 0,
                min_stock INTEGER NOT NULL DEFAULT 5,
                image_url TEXT,
                created_at TEXT NOT NULL
            );
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS stock_movements (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                variant_id INTEGER NOT NULL REFERENCES product_variants(id) ON DELETE CASCADE,
                user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
                movement_type TEXT NOT NULL CHECK(movement_type IN ('entrada', 'saida', 'ajuste')),
                quantity INTEGER NOT NULL,
                previous_stock INTEGER NOT NULL DEFAULT 0,
                resulting_stock INTEGER NOT NULL DEFAULT 0,
                reason TEXT,
                created_at TEXT NOT NULL
            );
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                store_id INTEGER NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
                external_order_id TEXT NOT NULL,
                channel TEXT NOT NULL CHECK(channel IN ('shopee', 'mercadolivre', 'tiktok', 'aliexpress', 'amazon', 'shein')),
                status TEXT NOT NULL DEFAULT 'pago' CHECK(status IN ('pago', 'separacao', 'enviado', 'entregue', 'cancelado')),
                customer_name TEXT NOT NULL,
                customer_document TEXT,
                total_amount REAL NOT NULL DEFAULT 0.0,
                notes TEXT,
                created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                UNIQUE(store_id, channel, external_order_id)
            );
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS order_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
                variant_id INTEGER REFERENCES product_variants(id) ON DELETE SET NULL,
                sku_snapshot TEXT NOT NULL,
                product_name_snapshot TEXT NOT NULL,
                variant_name_snapshot TEXT NOT NULL DEFAULT 'Padrão',
                quantity INTEGER NOT NULL CHECK(quantity > 0),
                unit_price REAL NOT NULL DEFAULT 0.0,
                subtotal REAL NOT NULL DEFAULT 0.0
            );
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS channel_connections (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                store_id INTEGER NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
                channel TEXT NOT NULL CHECK(channel IN ('aliexpress', 'amazon', 'mercadolivre', 'shein', 'shopee', 'tiktok')),
                mode TEXT NOT NULL DEFAULT 'sandbox' CHECK(mode IN ('sandbox', 'live')),
                status TEXT NOT NULL DEFAULT 'disconnected' CHECK(status IN ('disconnected', 'connected', 'error', 'token_expired')),
                seller_external_id TEXT,
                encrypted_access_token TEXT,
                encrypted_refresh_token TEXT,
                encrypted_api_secret TEXT,
                token_expires_at TEXT,
                auto_sync_stock INTEGER NOT NULL DEFAULT 1 CHECK(auto_sync_stock IN (0, 1)),
                sandbox_fail_rate REAL NOT NULL DEFAULT 0.0,
                sandbox_latency_ms INTEGER NOT NULL DEFAULT 45,
                last_sync_at TEXT,
                last_reconciled_at TEXT,
                last_error TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                UNIQUE(store_id, channel)
            );
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS channel_listings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                store_id INTEGER NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
                variant_id INTEGER NOT NULL REFERENCES product_variants(id) ON DELETE CASCADE,
                channel TEXT NOT NULL CHECK(channel IN ('aliexpress', 'amazon', 'mercadolivre', 'shein', 'shopee', 'tiktok')),
                external_item_id TEXT NOT NULL,
                external_variation_id TEXT,
                external_sku TEXT,
                price_override REAL,
                stock_buffer INTEGER NOT NULL DEFAULT 0 CHECK(stock_buffer >= 0),
                is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0, 1)),
                sync_status TEXT NOT NULL DEFAULT 'pending' CHECK(sync_status IN ('pending', 'synced', 'error', 'paused')),
                last_pushed_stock INTEGER,
                remote_stock_snapshot INTEGER,
                drift_detected INTEGER NOT NULL DEFAULT 0 CHECK(drift_detected IN (0, 1)),
                last_synced_at TEXT,
                last_error TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                UNIQUE(store_id, variant_id, channel)
            );
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS sync_jobs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                store_id INTEGER NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
                variant_id INTEGER NOT NULL REFERENCES product_variants(id) ON DELETE CASCADE,
                listing_id INTEGER REFERENCES channel_listings(id) ON DELETE CASCADE,
                channel TEXT NOT NULL CHECK(channel IN ('aliexpress', 'amazon', 'mercadolivre', 'shein', 'shopee', 'tiktok')),
                job_type TEXT NOT NULL DEFAULT 'stock_push' CHECK(job_type IN ('stock_push', 'price_push')),
                target_stock INTEGER,
                target_price REAL,
                trigger_source TEXT,
                status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending', 'processing', 'success', 'failed', 'dead_letter')),
                coalesced_count INTEGER NOT NULL DEFAULT 0,
                attempts INTEGER NOT NULL DEFAULT 0,
                max_attempts INTEGER NOT NULL DEFAULT 3,
                next_retry_at TEXT,
                last_error TEXT,
                latency_ms INTEGER,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS sync_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                store_id INTEGER NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
                job_id INTEGER REFERENCES sync_jobs(id) ON DELETE SET NULL,
                variant_id INTEGER REFERENCES product_variants(id) ON DELETE SET NULL,
                channel TEXT NOT NULL,
                event_type TEXT NOT NULL,
                direction TEXT NOT NULL DEFAULT 'outbound' CHECK(direction IN ('inbound', 'outbound', 'internal')),
                status TEXT NOT NULL CHECK(status IN ('success', 'error', 'warning', 'skipped')),
                message TEXT NOT NULL,
                payload_summary TEXT,
                latency_ms INTEGER DEFAULT 0,
                created_at TEXT NOT NULL
            );
        """)

        migracoes = {
            "stores": {
                "document": "TEXT",
                "phone": "TEXT",
                "address": "TEXT",
                "shopee_shop_id": "TEXT",
                "ml_user_id": "TEXT",
                "tiktok_shop_id": "TEXT",
                "aliexpress_seller_id": "TEXT",
                "amazon_seller_id": "TEXT",
                "shein_seller_id": "TEXT",
                "webhook_secret": "TEXT",
                "logo_url": "TEXT",
            },
            "products": {
                "category_id": "INTEGER",
                "description": "TEXT",
                "weight_g": "REAL DEFAULT 0.0",
                "length_cm": "REAL DEFAULT 0.0",
                "width_cm": "REAL DEFAULT 0.0",
                "height_cm": "REAL DEFAULT 0.0",
                "is_active": "INTEGER DEFAULT 1",
            },
            "product_variants": {
                "barcode": "TEXT",
                "variant_name": "TEXT DEFAULT 'Padrão'",
                "cost_price": "REAL DEFAULT 0.0",
                "min_stock": "INTEGER DEFAULT 5",
                "image_url": "TEXT",
            },
            "stock_movements": {
                "previous_stock": "INTEGER DEFAULT 0",
                "resulting_stock": "INTEGER DEFAULT 0",
                "reason": "TEXT",
                "user_id": "INTEGER",
            },
            "orders": {
                "customer_document": "TEXT",
                "notes": "TEXT",
                "created_by": "INTEGER",
                "updated_at": "TEXT",
            },
            "order_items": {
                "variant_name_snapshot": "TEXT DEFAULT 'Padrão'",
                "subtotal": "REAL DEFAULT 0.0",
            },
            "channel_connections": {
                "mode": "TEXT DEFAULT 'sandbox'",
                "status": "TEXT DEFAULT 'disconnected'",
                "seller_external_id": "TEXT",
                "encrypted_access_token": "TEXT",
                "encrypted_refresh_token": "TEXT",
                "encrypted_api_secret": "TEXT",
                "token_expires_at": "TEXT",
                "auto_sync_stock": "INTEGER DEFAULT 1",
                "sandbox_fail_rate": "REAL DEFAULT 0.0",
                "sandbox_latency_ms": "INTEGER DEFAULT 45",
                "last_sync_at": "TEXT",
                "last_reconciled_at": "TEXT",
                "last_error": "TEXT",
                "updated_at": "TEXT",
            },
            "channel_listings": {
                "external_variation_id": "TEXT",
                "external_sku": "TEXT",
                "price_override": "REAL",
                "stock_buffer": "INTEGER DEFAULT 0",
                "is_active": "INTEGER DEFAULT 1",
                "sync_status": "TEXT DEFAULT 'pending'",
                "last_pushed_stock": "INTEGER",
                "remote_stock_snapshot": "INTEGER",
                "drift_detected": "INTEGER DEFAULT 0",
                "last_synced_at": "TEXT",
                "last_error": "TEXT",
                "updated_at": "TEXT",
            },
            "sync_jobs": {
                "listing_id": "INTEGER",
                "target_stock": "INTEGER",
                "target_price": "REAL",
                "trigger_source": "TEXT DEFAULT 'manual'",
                "coalesced_count": "INTEGER DEFAULT 0",
                "attempts": "INTEGER DEFAULT 0",
                "max_attempts": "INTEGER DEFAULT 3",
                "next_retry_at": "TEXT",
                "last_error": "TEXT",
                "latency_ms": "INTEGER",
                "updated_at": "TEXT",
            },
            "sync_logs": {
                "job_id": "INTEGER",
                "variant_id": "INTEGER",
                "direction": "TEXT DEFAULT 'outbound'",
                "payload_summary": "TEXT",
                "latency_ms": "INTEGER",
            },
        }

        for tabela, colunas in migracoes.items():
            migrar_colunas_tabela(cursor, tabela, colunas)

        # Backfill de orders.updated_at para registros legados
        cursor.execute(
            "UPDATE orders SET updated_at = created_at WHERE updated_at IS NULL OR TRIM(updated_at) = '';"
        )

        # Backfill de webhook_secret para lojas já existentes
        cursor.execute("SELECT id FROM stores WHERE webhook_secret IS NULL OR TRIM(webhook_secret) = '';")
        for row in cursor.fetchall():
            cursor.execute(
                "UPDATE stores SET webhook_secret = ? WHERE id = ?;",
                (secrets.token_urlsafe(24), row["id"]),
            )

        # Índices operacionais e unicidade multi-tenant
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_users_email ON users(email);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_products_store ON products(store_id);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_products_category ON products(category_id);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_categories_store ON categories(store_id);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_variants_product ON product_variants(product_id);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_variants_sku ON product_variants(sku);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_movements_variant ON stock_movements(variant_id);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_movements_created ON stock_movements(created_at);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_orders_store ON orders(store_id);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_orders_channel ON orders(channel);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_orders_status ON orders(status);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_orders_created ON orders(created_at);")
        _criar_indice_unico_seguro(
            cursor,
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_orders_unique_ext ON orders(store_id, channel, external_order_id);",
            "orders(store_id, channel, external_order_id)",
        )
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_order_items_order ON order_items(order_id);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_order_items_variant ON order_items(variant_id);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_channel_conn_store ON channel_connections(store_id);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_channel_listings_store ON channel_listings(store_id, channel);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_channel_listings_variant ON channel_listings(variant_id);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_channel_listings_drift ON channel_listings(store_id, drift_detected);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_sync_jobs_store_status ON sync_jobs(store_id, status, next_retry_at);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_sync_jobs_variant ON sync_jobs(variant_id);")
        _criar_indice_unico_seguro(
            cursor,
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_sync_jobs_coalesce_pending "
            "ON sync_jobs(store_id, variant_id, channel, job_type) WHERE status = 'pending';",
            "sync_jobs(store_id, variant_id, channel, job_type) WHERE status = 'pending'",
        )
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_sync_logs_store_created ON sync_logs(store_id, id DESC);")

        _criar_indice_unico_seguro(
            cursor,
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_categories_store_name ON categories(store_id, LOWER(name));",
            "categories(store_id, name)",
        )
        for col in (
            "shopee_shop_id",
            "ml_user_id",
            "tiktok_shop_id",
            "aliexpress_seller_id",
            "amazon_seller_id",
            "shein_seller_id",
        ):
            _criar_indice_unico_seguro(
                cursor,
                f"CREATE UNIQUE INDEX IF NOT EXISTS idx_stores_unique_{col} ON stores({col}) WHERE {col} IS NOT NULL AND TRIM({col}) != '';",
                f"stores.{col}",
            )

        agora = utc_now_str()

        cursor.execute("SELECT id FROM stores LIMIT 1;")
        store_row = cursor.fetchone()
        if store_row:
            store_id = store_row["id"]
        else:
            cursor.execute(
                """
                INSERT INTO stores (name, document, phone, address, shopee_shop_id, webhook_secret, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    "Minha Loja Stoppa Core",
                    "00.000.000/0001-00",
                    "(11) 99999-9999",
                    "São Paulo, SP",
                    "SHOP123456",
                    secrets.token_urlsafe(24),
                    agora,
                ),
            )
            store_id = cursor.lastrowid
            print(f"[INICIALIZAÇÃO] Loja padrão criada (ID: {store_id}).")

        cursor.execute("SELECT COUNT(*) AS total FROM users;")
        if cursor.fetchone()["total"] == 0:
            senha_env = (os.environ.get("STOPPA_ADMIN_PASSWORD") or "").strip()
            senha_admin = senha_env if len(senha_env) >= 6 else "admin123"
            cursor.execute(
                """
                INSERT INTO users (store_id, name, email, password_hash, role, created_at)
                VALUES (?, ?, ?, ?, ?, ?);
                """,
                (
                    store_id,
                    "Administrador",
                    "admin@shopee.com",
                    generate_password_hash(senha_admin),
                    "owner",
                    agora,
                ),
            )
            print("[INICIALIZAÇÃO] Usuário administrador inicial criado (admin@shopee.com). Altere a senha padrão em produção.")

        cursor.execute("SELECT COUNT(*) AS total FROM categories WHERE store_id = ?;", (store_id,))
        if cursor.fetchone()["total"] == 0:
            for nome_cat in CATEGORIAS_PADRAO:
                cursor.execute(
                    """
                    INSERT INTO categories (store_id, name, created_at)
                    VALUES (?, ?, ?);
                    """,
                    (store_id, nome_cat, agora),
                )
            print(f"[INICIALIZAÇÃO] {len(CATEGORIAS_PADRAO)} categorias padrão cadastradas.")

        conn.commit()
    except Exception as e:
        conn.rollback()
        print(f"[ERRO] Falha ao inicializar o banco de dados: {e}")
        raise e
    finally:
        conn.close()


if __name__ == "__main__":
    inicializar_banco()
