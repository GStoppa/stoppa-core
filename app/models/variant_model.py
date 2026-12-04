from app.database import DatabaseConnection
from app.models.stock_movement_model import StockMovement
from app.utils.helpers import utc_now_str
from app.utils.upload import remover_imagem_produto


class StockConflictError(Exception):
    """Lançada quando o saldo físico mudou concorrentemente antes de um ajuste otimista."""


class ProductVariant:
    def __init__(
        self,
        product_id: int,
        sku: str,
        price: float,
        variant_name: str = "Padrão",
        cost_price: float = 0.0,
        stock_quantity: int = 0,
        min_stock: int = 5,
        barcode: str = None,
        image_url: str = None,
        id: int = None,
        created_at: str = None,
        product_name: str = None,
    ):
        self.id = id
        self.product_id = product_id
        self.sku = sku.strip().upper() if sku else ""
        self.barcode = barcode.strip() if barcode else None
        self.variant_name = variant_name.strip() if variant_name else "Padrão"

        self.cost_price = max(0.0, float(cost_price)) if cost_price is not None else 0.0
        self.price = max(0.0, float(price)) if price is not None else 0.0
        self.stock_quantity = max(0, int(stock_quantity)) if stock_quantity is not None else 0
        self.min_stock = max(1, int(min_stock)) if min_stock is not None else 5

        self.image_url = image_url.strip() if image_url else None
        self.created_at = created_at or utc_now_str()
        self.product_name = product_name

    @property
    def margin_percent(self) -> float:
        if self.price > 0:
            margem = ((self.price - self.cost_price) / self.price) * 100
            return round(margem, 2)
        return 0.0

    @property
    def display_name(self) -> str:
        if self.product_name:
            if self.variant_name and self.variant_name != "Padrão":
                return f"{self.product_name} - {self.variant_name}"
            return self.product_name
        return self.variant_name

    @classmethod
    def sku_existe(
        cls,
        sku: str,
        store_id: int,
        exclude_variant_id: int = None,
        exclude_variant_ids: list = None,
        cursor=None,
    ) -> bool:
        sku_limpo = sku.strip().upper()
        query = """
            SELECT pv.id
            FROM product_variants pv
            JOIN products p ON pv.product_id = p.id
            WHERE UPPER(pv.sku) = ? AND p.store_id = ?
        """
        params = [sku_limpo, store_id]

        ids_excluir = []
        if exclude_variant_id is not None:
            ids_excluir.append(exclude_variant_id)
        if exclude_variant_ids:
            ids_excluir.extend(exclude_variant_ids)

        if ids_excluir:
            placeholders = ",".join(["?"] * len(ids_excluir))
            query += f" AND pv.id NOT IN ({placeholders})"
            params.extend(ids_excluir)

        if cursor:
            cursor.execute(query, tuple(params))
            return cursor.fetchone() is not None

        with DatabaseConnection() as conn:
            c = conn.cursor()
            c.execute(query, tuple(params))
            return c.fetchone() is not None

    def salvar(self, cursor=None):
        def _executar(c):
            if self.id:
                query = """
                    UPDATE product_variants SET
                        sku = ?, barcode = ?, variant_name = ?, cost_price = ?,
                        price = ?, stock_quantity = ?, min_stock = ?, image_url = ?
                    WHERE id = ? AND product_id = ?
                """
                c.execute(
                    query,
                    (
                        self.sku,
                        self.barcode,
                        self.variant_name,
                        self.cost_price,
                        self.price,
                        self.stock_quantity,
                        self.min_stock,
                        self.image_url,
                        self.id,
                        self.product_id,
                    ),
                )
            else:
                query = """
                    INSERT INTO product_variants (
                        product_id, sku, barcode, variant_name, cost_price, price,
                        stock_quantity, min_stock, image_url, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """
                c.execute(
                    query,
                    (
                        self.product_id,
                        self.sku,
                        self.barcode,
                        self.variant_name,
                        self.cost_price,
                        self.price,
                        self.stock_quantity,
                        self.min_stock,
                        self.image_url,
                        self.created_at,
                    ),
                )
                self.id = c.lastrowid
            return self

        if cursor:
            return _executar(cursor)

        with DatabaseConnection() as conn:
            c = conn.cursor()
            res = _executar(c)
            return res

    @classmethod
    def buscar_por_id(cls, variant_id: int, store_id: int):
        with DatabaseConnection() as conn:
            cursor = conn.cursor()
            query = """
                SELECT pv.*, p.name AS product_name
                FROM product_variants pv
                JOIN products p ON pv.product_id = p.id
                WHERE pv.id = ? AND p.store_id = ?
            """
            cursor.execute(query, (variant_id, store_id))
            row = cursor.fetchone()
            if not row:
                return None
            return cls(
                id=row["id"],
                product_id=row["product_id"],
                sku=row["sku"],
                barcode=row["barcode"],
                variant_name=row["variant_name"],
                cost_price=row["cost_price"],
                price=row["price"],
                stock_quantity=row["stock_quantity"],
                min_stock=row["min_stock"],
                image_url=row["image_url"],
                created_at=row["created_at"],
                product_name=row["product_name"],
            )

    @classmethod
    def contar_por_produto(cls, product_id: int) -> int:
        with DatabaseConnection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT COUNT(*) AS total FROM product_variants WHERE product_id = ?",
                (product_id,),
            )
            row = cursor.fetchone()
            return row["total"] if row else 0

    @classmethod
    def contar_historico_produto(cls, product_id: int, store_id: int) -> tuple:
        """
        Retorna (total_movimentacoes, total_itens_pedidos) vinculados às variações de um produto.
        Usado para impedir exclusão física que violaria a imutabilidade da auditoria.
        """
        with DatabaseConnection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT COUNT(sm.id) AS total
                FROM stock_movements sm
                JOIN product_variants pv ON sm.variant_id = pv.id
                JOIN products p ON pv.product_id = p.id
                WHERE p.id = ? AND p.store_id = ?
                """,
                (product_id, store_id),
            )
            total_movs = cursor.fetchone()["total"]

            cursor.execute(
                """
                SELECT COUNT(oi.id) AS total
                FROM order_items oi
                JOIN product_variants pv ON oi.variant_id = pv.id
                JOIN products p ON pv.product_id = p.id
                WHERE p.id = ? AND p.store_id = ?
                """,
                (product_id, store_id),
            )
            total_orders = cursor.fetchone()["total"]
            return total_movs, total_orders

    @classmethod
    def atualizar_stock(
        cls,
        variant_id: int,
        store_id: int,
        new_stock: int,
        user_id: int = None,
        motivo: str = "Ajuste manual",
        expected_stock: int = None,
    ) -> bool:
        new_stock = max(0, int(new_stock))
        with DatabaseConnection(immediate=True) as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT pv.id, pv.stock_quantity, pv.sku
                FROM product_variants pv
                JOIN products p ON pv.product_id = p.id
                WHERE pv.id = ? AND p.store_id = ?
                """,
                (variant_id, store_id),
            )
            row = cursor.fetchone()
            if not row:
                return False

            old_stock = int(row["stock_quantity"])
            if expected_stock is not None and old_stock != int(expected_stock):
                raise StockConflictError(
                    f"O saldo do SKU '{row['sku']}' foi alterado concorrentemente para {old_stock} un "
                    f"(sua tela exibia {expected_stock} un). Recarregue a página antes de salvar o ajuste."
                )

            if old_stock == new_stock:
                return True

            diff = new_stock - old_stock

            cursor.execute(
                "UPDATE product_variants SET stock_quantity = ? WHERE id = ?",
                (new_stock, variant_id),
            )

            StockMovement(
                variant_id=variant_id,
                user_id=user_id,
                movement_type="ajuste",
                quantity=abs(diff),
                previous_stock=old_stock,
                resulting_stock=new_stock,
                reason=motivo,
            ).salvar(cursor=cursor)

            from app.services.sync_engine import SyncEngine
            SyncEngine.enfileirar_propagacao_variante(
                store_id=store_id,
                variant_id=variant_id,
                trigger_source="stock_adjust",
                cursor=cursor,
            )

        from app.services.sync_engine import SyncEngine
        SyncEngine.disparar_se_auto(store_id)
        return True

    @classmethod
    def registrar_movimento(
        cls,
        variant_id: int,
        store_id: int,
        user_id: int,
        tipo: str,
        quantidade: int,
        motivo: str,
    ) -> bool:
        quantidade = max(0, int(quantidade))
        with DatabaseConnection(immediate=True) as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT pv.id, pv.stock_quantity
                FROM product_variants pv
                JOIN products p ON pv.product_id = p.id
                WHERE pv.id = ? AND p.store_id = ?
                """,
                (variant_id, store_id),
            )
            row = cursor.fetchone()
            if not row:
                return False

            old_stock = int(row["stock_quantity"])

            if tipo == "entrada":
                if quantidade <= 0:
                    return False
                new_stock = old_stock + quantidade
                qtd_mov = quantidade
                cursor.execute(
                    "UPDATE product_variants SET stock_quantity = stock_quantity + ? WHERE id = ?",
                    (quantidade, variant_id),
                )
            elif tipo == "saida":
                if quantidade <= 0 or old_stock < quantidade:
                    return False
                new_stock = old_stock - quantidade
                qtd_mov = quantidade
                cursor.execute(
                    "UPDATE product_variants SET stock_quantity = stock_quantity - ? WHERE id = ? AND stock_quantity >= ?",
                    (quantidade, variant_id, quantidade),
                )
                if cursor.rowcount != 1:
                    return False
            elif tipo == "ajuste":
                new_stock = quantidade
                if new_stock == old_stock:
                    return True
                qtd_mov = abs(new_stock - old_stock)
                cursor.execute(
                    "UPDATE product_variants SET stock_quantity = ? WHERE id = ?",
                    (new_stock, variant_id),
                )
            else:
                return False

            StockMovement(
                variant_id=variant_id,
                user_id=user_id,
                movement_type=tipo,
                quantity=qtd_mov,
                previous_stock=old_stock,
                resulting_stock=new_stock,
                reason=motivo,
            ).salvar(cursor=cursor)

            from app.services.sync_engine import SyncEngine
            SyncEngine.enfileirar_propagacao_variante(
                store_id=store_id,
                variant_id=variant_id,
                trigger_source=f"movement:{tipo}",
                cursor=cursor,
            )

        from app.services.sync_engine import SyncEngine
        SyncEngine.disparar_se_auto(store_id)
        return True

    @classmethod
    def excluir_seguro(cls, variant_id: int, store_id: int) -> tuple[bool, str]:
        """
        Exclui uma variação de forma atômica (BEGIN IMMEDIATE), eliminando TOCTOU:
        valida dentro da mesma transação se o anúncio mantém ao menos 1 outra variação
        e se não existem movimentações de auditoria nem itens de pedido vinculados.
        """
        image_to_remove = None
        listings_para_zerar = []

        with DatabaseConnection(immediate=True) as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT pv.id, pv.sku, pv.variant_name, pv.image_url, pv.product_id
                FROM product_variants pv
                JOIN products p ON pv.product_id = p.id
                WHERE pv.id = ? AND p.store_id = ?
                """,
                (variant_id, store_id),
            )
            row = cursor.fetchone()
            if not row:
                return False, "Variação não encontrada."

            cursor.execute(
                "SELECT COUNT(*) AS total FROM product_variants WHERE product_id = ?",
                (row["product_id"],),
            )
            if int(cursor.fetchone()["total"] or 0) <= 1:
                return (
                    False,
                    "Não é possível excluir esta variação. O anúncio deve manter pelo menos uma variação ativa.",
                )

            cursor.execute(
                "SELECT COUNT(*) AS total FROM stock_movements WHERE variant_id = ?",
                (variant_id,),
            )
            total_movs = int(cursor.fetchone()["total"] or 0)

            cursor.execute(
                "SELECT COUNT(*) AS total FROM order_items WHERE variant_id = ?",
                (variant_id,),
            )
            total_orders = int(cursor.fetchone()["total"] or 0)

            if total_movs > 0 or total_orders > 0:
                return (
                    False,
                    f"Não é possível excluir a variação '{row['variant_name']}' ({row['sku']}) pois existem "
                    f"{total_movs} movimentação(ões) e {total_orders} item(ns) em pedidos vinculados. "
                    "Para retirar o item de circulação, ajuste o saldo de estoque para 0.",
                )

            # Captura anúncios conectados para zerar estoque nos canais antes da remoção
            cursor.execute(
                """
                SELECT cl.id, cl.channel, cl.external_item_id
                FROM channel_listings cl
                JOIN channel_connections cc
                  ON cc.store_id = cl.store_id AND cc.channel = cl.channel
                WHERE cl.store_id = ? AND cl.variant_id = ? AND cl.is_active = 1 AND cc.status = 'connected'
                """,
                (store_id, variant_id),
            )
            listings_para_zerar = [dict(r) for r in cursor.fetchall()]

            image_to_remove = row["image_url"]
            cursor.execute("DELETE FROM product_variants WHERE id = ?", (variant_id,))
            nome_var = row["variant_name"]
            sku_var = row["sku"]

        # Despacha zeragem best-effort para anúncios que estavam publicados
        if listings_para_zerar:
            from app.models.channel_connection_model import ChannelConnection
            from app.models.channel_listing_model import ChannelListing
            from app.integrations.registry import get_connector
            for item in listings_para_zerar:
                conn_obj = ChannelConnection.buscar_por_canal(store_id, item["channel"])
                if conn_obj and conn_obj.status == "connected":
                    dummy_listing = ChannelListing(
                        store_id=store_id,
                        variant_id=variant_id,
                        channel=item["channel"],
                        external_item_id=item["external_item_id"],
                    )
                    try:
                        get_connector(conn_obj).push_stock(dummy_listing, 0)
                    except Exception:
                        pass

        if image_to_remove:
            remover_imagem_produto(image_to_remove)

        return True, f"Variação '{nome_var}' ({sku_var}) excluída com sucesso."

    @classmethod
    def excluir(cls, variant_id: int, store_id: int) -> bool:
        ok, _ = cls.excluir_seguro(variant_id, store_id)
        return ok
