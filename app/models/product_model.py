from app.database import DatabaseConnection
from app.models.variant_model import ProductVariant
from app.utils.helpers import escapar_like, utc_now_str
from app.utils.upload import remover_imagem_produto

class Product:
    def __init__(self, store_id: int, name: str, category_id: int = None, 
                 description: str = None, weight_g: float = 0.0, 
                 length_cm: float = 0.0, width_cm: float = 0.0, 
                 height_cm: float = 0.0, is_active: int = 1, 
                 variants: list = None, id: int = None, 
                 created_at: str = None, category_name: str = None):
        self.id = id
        self.store_id = store_id
        self.category_id = category_id
        self.name = name.strip() if name else ""
        self.description = description.strip() if description else None
        self.weight_g = max(0.0, float(weight_g)) if weight_g is not None else 0.0
        self.length_cm = max(0.0, float(length_cm)) if length_cm is not None else 0.0
        self.width_cm = max(0.0, float(width_cm)) if width_cm is not None else 0.0
        self.height_cm = max(0.0, float(height_cm)) if height_cm is not None else 0.0
        self.is_active = 1 if is_active in [1, "1", True] else 0
        self.variants = variants or []
        self.created_at = created_at or utc_now_str()
        self.category_name = category_name

    @property
    def total_stock(self) -> int:
        return sum(v.stock_quantity for v in self.variants)

    @property
    def min_price(self) -> float:
        if not self.variants:
            return 0.0
        return min(v.price for v in self.variants)

    @property
    def max_price(self) -> float:
        if not self.variants:
            return 0.0
        return max(v.price for v in self.variants)

    @property
    def price_range(self) -> str:
        if not self.variants:
            return "R$ 0,00"
        p_min = self.min_price
        p_max = self.max_price
        if p_min == p_max:
            return f"R$ {p_min:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        return f"R$ {p_min:,.2f} - R$ {p_max:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")

    @property
    def has_low_stock_variant(self) -> bool:
        return any(0 < v.stock_quantity <= v.min_stock for v in self.variants)

    @property
    def has_out_of_stock_variant(self) -> bool:
        return any(v.stock_quantity == 0 for v in self.variants)

    @classmethod
    def _construir_filtros(cls, store_id: int, busca: str = None, category_id: int = None, status: str = None):
        sql_where = " WHERE p.store_id = ?"
        params = [store_id]

        if busca:
            sql_where += " AND (p.name LIKE ? ESCAPE '\\' OR pv.sku LIKE ? ESCAPE '\\' OR pv.barcode LIKE ? ESCAPE '\\')"
            t = f"%{escapar_like(busca.strip())}%"
            params.extend([t, t, t])

        if category_id:
            sql_where += " AND p.category_id = ?"
            params.append(category_id)

        if status == "ativo":
            sql_where += " AND p.is_active = 1"
        elif status == "inativo":
            sql_where += " AND p.is_active = 0"
        elif status == "baixo":
            sql_where += " AND p.is_active = 1 AND pv.stock_quantity > 0 AND pv.stock_quantity <= pv.min_stock"
        elif status == "esgotado":
            sql_where += " AND p.is_active = 1 AND pv.stock_quantity = 0"

        return sql_where, params

    @classmethod
    def contar_por_loja(cls, store_id: int, busca: str = None, category_id: int = None, status: str = None) -> int:
        with DatabaseConnection() as conn:
            cursor = conn.cursor()
            sql_where, params = cls._construir_filtros(store_id, busca, category_id, status)
            query = f"""
                SELECT COUNT(DISTINCT p.id) AS total
                FROM products p
                LEFT JOIN product_variants pv ON pv.product_id = p.id
                {sql_where}
            """
            cursor.execute(query, tuple(params))
            row = cursor.fetchone()
            return row["total"] if row else 0

    @classmethod
    def _instanciar_variante(cls, vr, product_name: str):
        return ProductVariant(
            id=vr["id"],
            product_id=vr["product_id"],
            sku=vr["sku"],
            barcode=vr["barcode"],
            variant_name=vr["variant_name"],
            cost_price=vr["cost_price"],
            price=vr["price"],
            stock_quantity=vr["stock_quantity"],
            min_stock=vr["min_stock"],
            image_url=vr["image_url"],
            created_at=vr["created_at"],
            product_name=product_name,
        )

    @classmethod
    def _instanciar_produto(cls, row, variantes: list):
        keys = row.keys()
        return cls(
            id=row["id"],
            store_id=row["store_id"],
            category_id=row["category_id"],
            name=row["name"],
            description=row["description"],
            weight_g=row["weight_g"] if "weight_g" in keys else 0.0,
            length_cm=row["length_cm"] if "length_cm" in keys else 0.0,
            width_cm=row["width_cm"] if "width_cm" in keys else 0.0,
            height_cm=row["height_cm"] if "height_cm" in keys else 0.0,
            is_active=row["is_active"],
            created_at=row["created_at"],
            category_name=row["category_name"],
            variants=variantes,
        )

    @classmethod
    def listar_por_loja(cls, store_id: int, busca: str = None, category_id: int = None, 
                        status: str = None, limite: int = 10, offset: int = 0):
        with DatabaseConnection() as conn:
            cursor = conn.cursor()
            sql_where, params = cls._construir_filtros(store_id, busca, category_id, status)
            query = f"""
                SELECT DISTINCT p.*, c.name AS category_name
                FROM products p
                LEFT JOIN categories c ON p.category_id = c.id
                LEFT JOIN product_variants pv ON pv.product_id = p.id
                {sql_where}
                ORDER BY p.id DESC
                LIMIT ? OFFSET ?
            """
            params.extend([limite, offset])
            cursor.execute(query, tuple(params))
            rows = cursor.fetchall()
            if not rows:
                return []

            nomes_por_id = {r["id"]: r["name"] for r in rows}
            placeholders = ",".join(["?"] * len(rows))
            cursor.execute(
                f"SELECT * FROM product_variants WHERE product_id IN ({placeholders}) ORDER BY id ASC",
                tuple(nomes_por_id.keys()),
            )
            variantes_por_prod = {pid: [] for pid in nomes_por_id}
            for vr in cursor.fetchall():
                pid = vr["product_id"]
                variantes_por_prod[pid].append(cls._instanciar_variante(vr, nomes_por_id[pid]))

            return [cls._instanciar_produto(r, variantes_por_prod.get(r["id"], [])) for r in rows]

    @classmethod
    def buscar_por_id(cls, product_id: int, store_id: int):
        with DatabaseConnection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT p.*, c.name AS category_name
                FROM products p
                LEFT JOIN categories c ON p.category_id = c.id
                WHERE p.id = ? AND p.store_id = ?
            """, (product_id, store_id))
            row = cursor.fetchone()
            if not row:
                return None

            cursor.execute("""
                SELECT * FROM product_variants
                WHERE product_id = ?
                ORDER BY id ASC
            """, (product_id,))
            variantes = [cls._instanciar_variante(vr, row["name"]) for vr in cursor.fetchall()]
            return cls._instanciar_produto(row, variantes)

    def salvar(self, cursor=None):
        def _executar(c):
            if self.id:
                query = """
                    UPDATE products SET
                        category_id = ?, name = ?, description = ?,
                        weight_g = ?, length_cm = ?, width_cm = ?, height_cm = ?,
                        is_active = ?
                    WHERE id = ? AND store_id = ?
                """
                c.execute(query, (
                    self.category_id, self.name, self.description,
                    self.weight_g, self.length_cm, self.width_cm, self.height_cm,
                    self.is_active, self.id, self.store_id
                ))
            else:
                query = """
                    INSERT INTO products (
                        store_id, category_id, name, description,
                        weight_g, length_cm, width_cm, height_cm, is_active, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """
                c.execute(query, (
                    self.store_id, self.category_id, self.name, self.description,
                    self.weight_g, self.length_cm, self.width_cm, self.height_cm,
                    self.is_active, self.created_at
                ))
                self.id = c.lastrowid

            for v in self.variants:
                v.product_id = self.id
                v.salvar(cursor=c)

            return self

        if cursor:
            return _executar(cursor)

        with DatabaseConnection() as conn:
            c = conn.cursor()
            res = _executar(c)
            return res

    @classmethod
    def excluir_seguro(cls, product_id: int, store_id: int) -> tuple[bool, str]:
        """
        Exclui um produto atomicamente (BEGIN IMMEDIATE), validando dentro da mesma transação
        a ausência de histórico em stock_movements e order_items, além de zerar anúncios ativos.
        """
        images_to_remove = []
        listings_para_zerar = []

        with DatabaseConnection(immediate=True) as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT id, name FROM products WHERE id = ? AND store_id = ?",
                (product_id, store_id),
            )
            prod_row = cursor.fetchone()
            if not prod_row:
                return False, "Produto não encontrado."

            cursor.execute(
                """
                SELECT COUNT(sm.id) AS total
                FROM stock_movements sm
                JOIN product_variants pv ON sm.variant_id = pv.id
                WHERE pv.product_id = ?
                """,
                (product_id,),
            )
            total_movs = int(cursor.fetchone()["total"] or 0)

            cursor.execute(
                """
                SELECT COUNT(oi.id) AS total
                FROM order_items oi
                JOIN product_variants pv ON oi.variant_id = pv.id
                WHERE pv.product_id = ?
                """,
                (product_id,),
            )
            total_orders = int(cursor.fetchone()["total"] or 0)

            if total_movs > 0 or total_orders > 0:
                return (
                    False,
                    f"Não é possível excluir '{prod_row['name']}' pois existem {total_movs} registro(s) na auditoria de estoque "
                    f"e {total_orders} item(ns) em pedidos vinculados. Para preservar a rastreabilidade, edite o anúncio e "
                    "altere o status para 'Inativo (Pausado)'.",
                )

            cursor.execute(
                """
                SELECT cl.variant_id, cl.channel, cl.external_item_id
                FROM channel_listings cl
                JOIN product_variants pv ON cl.variant_id = pv.id
                JOIN channel_connections cc ON cc.store_id = cl.store_id AND cc.channel = cl.channel
                WHERE pv.product_id = ? AND cl.store_id = ? AND cl.is_active = 1 AND cc.status = 'connected'
                """,
                (product_id, store_id),
            )
            listings_para_zerar = [dict(r) for r in cursor.fetchall()]

            cursor.execute(
                "SELECT image_url FROM product_variants WHERE product_id = ? AND image_url IS NOT NULL",
                (product_id,),
            )
            images_to_remove = [r["image_url"] for r in cursor.fetchall() if r["image_url"]]

            cursor.execute("DELETE FROM products WHERE id = ? AND store_id = ?", (product_id, store_id))
            nome_prod = prod_row["name"]

        if listings_para_zerar:
            from app.models.channel_connection_model import ChannelConnection
            from app.models.channel_listing_model import ChannelListing
            from app.integrations.registry import get_connector
            for item in listings_para_zerar:
                conn_obj = ChannelConnection.buscar_por_canal(store_id, item["channel"])
                if conn_obj and conn_obj.status == "connected":
                    dummy = ChannelListing(
                        store_id=store_id,
                        variant_id=item["variant_id"],
                        channel=item["channel"],
                        external_item_id=item["external_item_id"],
                    )
                    try:
                        get_connector(conn_obj).push_stock(dummy, 0)
                    except Exception:
                        pass

        for img in images_to_remove:
            remover_imagem_produto(img)

        return True, f"Produto '{nome_prod}' excluído com sucesso."

    @classmethod
    def excluir(cls, product_id: int, store_id: int):
        cls.excluir_seguro(product_id, store_id)

    @classmethod
    def obter_metricas_dashboard(cls, store_id: int):
        with DatabaseConnection() as conn:
            cursor = conn.cursor()

            # 1. Total de anúncios ativos
            cursor.execute("SELECT COUNT(*) AS total FROM products WHERE store_id = ? AND is_active = 1", (store_id,))
            total_produtos = cursor.fetchone()["total"]

            # 2. Variações em alerta (estoque baixo)
            cursor.execute("""
                SELECT COUNT(pv.id) AS baixo
                FROM product_variants pv
                JOIN products p ON pv.product_id = p.id
                WHERE p.store_id = ? AND p.is_active = 1 AND pv.stock_quantity > 0 AND pv.stock_quantity <= pv.min_stock
            """, (store_id,))
            baixo_estoque = cursor.fetchone()["baixo"]

            # 3. Variações com estoque zerado
            cursor.execute("""
                SELECT COUNT(pv.id) AS esgotados
                FROM product_variants pv
                JOIN products p ON pv.product_id = p.id
                WHERE p.store_id = ? AND p.is_active = 1 AND pv.stock_quantity = 0
            """, (store_id,))
            esgotados = cursor.fetchone()["esgotados"]

            # 4. Agregações físicas e financeiras: Peças totais, SKUs, Valor de Venda e Custo Total
            cursor.execute("""
                SELECT 
                    COUNT(pv.id) AS total_variacoes,
                    COALESCE(SUM(pv.stock_quantity), 0) AS total_unidades,
                    COALESCE(SUM(pv.stock_quantity * pv.price), 0.0) AS valor_estoque,
                    COALESCE(SUM(pv.stock_quantity * pv.cost_price), 0.0) AS custo_estoque
                FROM products p
                JOIN product_variants pv ON pv.product_id = p.id
                WHERE p.store_id = ? AND p.is_active = 1
            """, (store_id,))
            fin = cursor.fetchone()

            total_unidades = fin["total_unidades"]
            total_variacoes = fin["total_variacoes"]
            valor_estoque = fin["valor_estoque"]
            custo_estoque = fin["custo_estoque"]
            lucro_projetado = round(valor_estoque - custo_estoque, 2)

            return {
                "total_produtos": total_produtos,
                "total_variacoes": total_variacoes,
                "total_unidades": total_unidades,
                "baixo_estoque": baixo_estoque,
                "esgotados": esgotados,
                "valor_estoque": valor_estoque,
                "custo_estoque": custo_estoque,
                "lucro_projetado": lucro_projetado
            }

    @classmethod
    def listar_produtos_criticos(cls, store_id: int, limite: int = 5):
        with DatabaseConnection() as conn:
            cursor = conn.cursor()
            query = """
                SELECT pv.*, p.name AS product_name
                FROM product_variants pv
                JOIN products p ON pv.product_id = p.id
                WHERE p.store_id = ? AND p.is_active = 1 AND pv.stock_quantity <= pv.min_stock
                ORDER BY pv.stock_quantity ASC, pv.id ASC
                LIMIT ?
            """
            cursor.execute(query, (store_id, limite))
            rows = cursor.fetchall()
            return [
                cls._instanciar_variante(r, r["product_name"])
                for r in rows
            ]