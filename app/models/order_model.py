import hmac
import secrets
from app.database import DatabaseConnection
from app.models.stock_movement_model import StockMovement
from app.utils.helpers import escapar_like, parse_float_finito, utc_now_str, utc_stamp_compact


VALID_CHANNELS = {
    "aliexpress": "AliExpress",
    "amazon": "Amazon",
    "mercadolivre": "Mercado Livre",
    "shein": "Shein",
    "shopee": "Shopee",
    "tiktok": "TikTok Shop",
}

CHANNEL_PREFIXES = {
    "aliexpress": "ALI",
    "amazon": "AMZ",
    "mercadolivre": "MLB",
    "shein": "SHN",
    "shopee": "SHP",
    "tiktok": "TTS",
}

CHANNEL_STORE_COLUMNS = {
    "aliexpress": "aliexpress_seller_id",
    "amazon": "amazon_seller_id",
    "mercadolivre": "ml_user_id",
    "shein": "shein_seller_id",
    "shopee": "shopee_shop_id",
    "tiktok": "tiktok_shop_id",
}

VALID_STATUSES = {
    "pago": "Pago",
    "separacao": "Em Separação",
    "enviado": "Enviado",
    "entregue": "Entregue",
    "cancelado": "Cancelado",
}


class OrderValidationError(Exception):
    """Erro de validação de dados do pedido."""


class OrderNotFoundError(Exception):
    """Erro quando loja, pedido ou SKU não é localizado."""


class OrderAuthError(Exception):
    """Erro de autenticação de webhook (segredo ausente ou inválido)."""


class InsufficientStockError(Exception):
    """Erro quando o saldo físico da variante é insuficiente para cobrir a venda."""

    def __init__(self, message: str, sku: str = None, available: int = 0, requested: int = 0):
        super().__init__(message)
        self.sku = sku
        self.available = available
        self.requested = requested


class OrderItem:
    def __init__(
        self,
        sku_snapshot: str,
        product_name_snapshot: str,
        quantity: int,
        unit_price: float,
        variant_id: int = None,
        variant_name_snapshot: str = "Padrão",
        subtotal: float = None,
        order_id: int = None,
        id: int = None,
        image_url: str = None,
        current_stock: int = None,
    ):
        self.id = id
        self.order_id = order_id
        self.variant_id = variant_id
        self.sku_snapshot = (sku_snapshot or "").strip().upper()
        self.product_name_snapshot = (product_name_snapshot or "").strip()
        self.variant_name_snapshot = (variant_name_snapshot or "Padrão").strip()
        self.quantity = max(1, int(quantity))
        self.unit_price = round(max(0.0, float(unit_price)), 2)
        self.subtotal = (
            round(float(subtotal), 2)
            if subtotal is not None
            else round(self.quantity * self.unit_price, 2)
        )
        self.image_url = image_url
        self.current_stock = current_stock

    @property
    def display_name(self) -> str:
        if self.variant_name_snapshot and self.variant_name_snapshot != "Padrão":
            return f"{self.product_name_snapshot} - {self.variant_name_snapshot}"
        return self.product_name_snapshot

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "variant_id": self.variant_id,
            "sku": self.sku_snapshot,
            "product_name": self.product_name_snapshot,
            "variant_name": self.variant_name_snapshot,
            "quantity": self.quantity,
            "unit_price": self.unit_price,
            "subtotal": self.subtotal,
        }


class Order:
    def __init__(
        self,
        store_id: int,
        external_order_id: str,
        channel: str,
        customer_name: str,
        status: str = "pago",
        customer_document: str = None,
        total_amount: float = 0.0,
        notes: str = None,
        created_by: int = None,
        items: list = None,
        id: int = None,
        created_at: str = None,
        updated_at: str = None,
        creator_name: str = None,
    ):
        agora = utc_now_str()
        self.id = id
        self.store_id = store_id
        self.external_order_id = (external_order_id or "").strip().upper()
        self.channel = (channel or "").strip().lower()
        self.status = (status or "pago").strip().lower()
        self.customer_name = (customer_name or "").strip()
        self.customer_document = customer_document.strip() if customer_document else None
        self.total_amount = round(max(0.0, float(total_amount or 0.0)), 2)
        self.notes = notes.strip() if notes else None
        self.created_by = created_by
        self.items = items or []
        self.created_at = created_at or agora
        self.updated_at = updated_at or self.created_at
        self.creator_name = creator_name

    @property
    def channel_label(self) -> str:
        return VALID_CHANNELS.get(self.channel, self.channel.capitalize())

    @property
    def status_label(self) -> str:
        return VALID_STATUSES.get(self.status, self.status.capitalize())

    @property
    def total_units(self) -> int:
        return sum(item.quantity for item in self.items)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "store_id": self.store_id,
            "external_order_id": self.external_order_id,
            "channel": self.channel,
            "channel_label": self.channel_label,
            "status": self.status,
            "status_label": self.status_label,
            "customer_name": self.customer_name,
            "customer_document": self.customer_document,
            "total_amount": self.total_amount,
            "total_units": self.total_units,
            "notes": self.notes,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "items": [i.to_dict() for i in self.items],
        }

    @classmethod
    def gerar_codigo_externo(cls, channel: str) -> str:
        prefix = CHANNEL_PREFIXES.get((channel or "").lower(), "PED")
        stamp = utc_stamp_compact()
        sufixo = secrets.token_hex(3).upper()
        return f"{prefix}-{stamp}-{sufixo}"

    @classmethod
    def validar_webhook_secret(cls, store_id: int, provided_secret: str) -> bool:
        if not provided_secret or not isinstance(provided_secret, str):
            return False
        with DatabaseConnection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT webhook_secret FROM stores WHERE id = ?", (store_id,))
            row = cursor.fetchone()
            if not row or not row["webhook_secret"]:
                return False
            return hmac.compare_digest(row["webhook_secret"], provided_secret.strip())

    @classmethod
    def resolver_loja_webhook(
        cls,
        channel: str,
        payload: dict,
        provided_secret: str = None,
        require_secret: bool = True,
    ) -> int:
        canal = (channel or "").strip().lower()
        if canal not in VALID_CHANNELS:
            raise OrderValidationError(f"Canal '{channel}' não é suportado pelo barramento.")

        msg_auth_generica = (
            "Credenciais de autenticação de webhook inválidas ou loja não autorizada (cabeçalho 'X-Webhook-Secret')."
        )
        if require_secret:
            if not isinstance(provided_secret, str) or not provided_secret.strip():
                raise OrderAuthError(msg_auth_generica)

        with DatabaseConnection() as conn:
            cursor = conn.cursor()
            store_row = None

            raw_store_id = payload.get("store_id")
            if raw_store_id is not None and str(raw_store_id).strip() != "":
                if isinstance(raw_store_id, bool):
                    raise OrderValidationError("O campo 'store_id' deve ser numérico.")
                try:
                    sid = int(raw_store_id)
                except (ValueError, TypeError):
                    raise OrderValidationError("O campo 'store_id' deve ser numérico.")

                cursor.execute("SELECT id, webhook_secret FROM stores WHERE id = ?", (sid,))
                store_row = cursor.fetchone()
            else:
                coluna_canal = CHANNEL_STORE_COLUMNS[canal]
                identificador_externo = (
                    payload.get("seller_id")
                    or payload.get("shop_id")
                    or payload.get("account_id")
                    or payload.get(coluna_canal)
                )

                if not identificador_externo:
                    raise OrderValidationError(
                        "Informe 'store_id' ou o identificador da conta do marketplace ('shop_id' / 'seller_id') no payload."
                    )

                cursor.execute(
                    f"SELECT id, webhook_secret FROM stores WHERE LOWER(TRIM({coluna_canal})) = LOWER(?) LIMIT 1",
                    (str(identificador_externo).strip(),),
                )
                store_row = cursor.fetchone()

            if require_secret:
                esperado = (store_row["webhook_secret"] or "") if store_row else ""
                if not store_row or not esperado or not hmac.compare_digest(esperado, provided_secret.strip()):
                    raise OrderAuthError(msg_auth_generica)
            elif not store_row:
                raise OrderNotFoundError("Loja não localizada para o webhook informado.")

            return store_row["id"]

    @classmethod
    def _carregar_itens_em_lote(cls, cursor, order_ids: list) -> dict:
        if not order_ids:
            return {}

        placeholders = ",".join(["?"] * len(order_ids))
        query = f"""
            SELECT oi.*, pv.image_url, pv.stock_quantity AS current_stock
            FROM order_items oi
            LEFT JOIN product_variants pv ON oi.variant_id = pv.id
            WHERE oi.order_id IN ({placeholders})
            ORDER BY oi.id ASC
        """
        cursor.execute(query, tuple(order_ids))
        mapa = {oid: [] for oid in order_ids}
        for row in cursor.fetchall():
            keys = row.keys()
            item = OrderItem(
                id=row["id"],
                order_id=row["order_id"],
                variant_id=row["variant_id"],
                sku_snapshot=row["sku_snapshot"],
                product_name_snapshot=row["product_name_snapshot"],
                variant_name_snapshot=row["variant_name_snapshot"] if "variant_name_snapshot" in keys else "Padrão",
                quantity=row["quantity"],
                unit_price=row["unit_price"],
                subtotal=row["subtotal"] if "subtotal" in keys else None,
                image_url=row["image_url"] if "image_url" in keys else None,
                current_stock=row["current_stock"] if "current_stock" in keys else None,
            )
            mapa[row["order_id"]].append(item)
        return mapa

    @classmethod
    def _montar_pedido(cls, row, items: list = None):
        keys = row.keys()
        return cls(
            id=row["id"],
            store_id=row["store_id"],
            external_order_id=row["external_order_id"],
            channel=row["channel"],
            status=row["status"],
            customer_name=row["customer_name"],
            customer_document=row["customer_document"] if "customer_document" in keys else None,
            total_amount=row["total_amount"],
            notes=row["notes"] if "notes" in keys else None,
            created_by=row["created_by"] if "created_by" in keys else None,
            items=items or [],
            created_at=row["created_at"],
            updated_at=row["updated_at"] if "updated_at" in keys else row["created_at"],
            creator_name=row["creator_name"] if "creator_name" in keys else None,
        )

    @classmethod
    def buscar_por_id(cls, order_id: int, store_id: int, cursor=None):
        def _executar(c):
            c.execute(
                """
                SELECT o.*, u.name AS creator_name
                FROM orders o
                LEFT JOIN users u ON o.created_by = u.id
                WHERE o.id = ? AND o.store_id = ?
                """,
                (order_id, store_id),
            )
            row = c.fetchone()
            if not row:
                return None
            itens_map = cls._carregar_itens_em_lote(c, [row["id"]])
            return cls._montar_pedido(row, itens_map.get(row["id"], []))

        if cursor:
            return _executar(cursor)

        with DatabaseConnection() as conn:
            return _executar(conn.cursor())

    @classmethod
    def criar_pedido_com_baixa(
        cls,
        store_id: int,
        channel: str,
        customer_name: str,
        items_input: list,
        external_order_id: str = None,
        customer_document: str = None,
        status: str = "pago",
        notes: str = None,
        user_id: int = None,
        origem_label: str = "Webhook",
    ):
        """
        Registra o pedido e seus itens em transação atômica (BEGIN IMMEDIATE), abatendo
        o saldo físico de cada variante ativa e gravando a saída imutável em stock_movements.
        Retorna tupla (Order, criado_agora: bool).
        """
        canal = (channel or "").strip().lower()
        if canal not in VALID_CHANNELS:
            raise OrderValidationError(
                f"Canal '{channel}' inválido. Valores aceitos: {', '.join(VALID_CHANNELS.keys())}."
            )

        status_limpo = (status or "pago").strip().lower()
        if status_limpo not in VALID_STATUSES or status_limpo == "cancelado":
            raise OrderValidationError(
                "Status inicial inválido para confirmação de venda. Utilize 'pago', 'separacao', 'enviado' ou 'entregue'."
            )

        cliente = str(customer_name or "").strip()
        if not cliente:
            raise OrderValidationError("O nome do cliente é obrigatório para registrar o pedido.")

        if not items_input or not isinstance(items_input, list):
            raise OrderValidationError("O pedido deve conter ao menos 1 item válido.")

        codigo_externo = (
            str(external_order_id).strip().upper()
            if external_order_id is not None and str(external_order_id).strip()
            else cls.gerar_codigo_externo(canal)
        )

        agora = utc_now_str()
        canal_nome = VALID_CHANNELS[canal]

        with DatabaseConnection(immediate=True) as conn:
            cursor = conn.cursor()

            # 1. Verificação de idempotência (evita baixa duplicada em reenvio de webhook)
            cursor.execute(
                """
                SELECT id FROM orders
                WHERE store_id = ? AND channel = ? AND external_order_id = ?
                """,
                (store_id, canal, codigo_externo),
            )
            existente = cursor.fetchone()
            if existente:
                pedido_existente = cls.buscar_por_id(existente["id"], store_id, cursor=cursor)
                return pedido_existente, False

            itens_preparados = []
            movimentos_preparados = []
            total_pedido = 0.0

            # 2. Validação e baixa atômica de estoque de cada item dentro da mesma transação
            for idx, raw_item in enumerate(items_input, start=1):
                if not isinstance(raw_item, dict):
                    raise OrderValidationError(f"Formato inválido no item #{idx} do pedido.")

                raw_qty = raw_item.get("quantity")
                if isinstance(raw_qty, bool):
                    raise OrderValidationError(f"Quantidade inválida no item #{idx}.")
                try:
                    qtd = int(raw_qty)
                    if str(raw_qty).strip() != str(qtd) and isinstance(raw_qty, float) and not raw_qty.is_integer():
                        raise ValueError()
                except (ValueError, TypeError):
                    raise OrderValidationError(f"Quantidade inválida no item #{idx}.")

                if qtd <= 0:
                    raise OrderValidationError(f"A quantidade do item #{idx} deve ser maior que zero.")

                raw_vid = raw_item.get("variant_id")
                sku_busca = str(raw_item.get("sku") or "").strip().upper()
                ext_item_busca = str(raw_item.get("external_item_id") or "").strip()

                v_row = None
                if raw_vid is not None and str(raw_vid).strip() != "":
                    if isinstance(raw_vid, bool):
                        raise OrderValidationError(f"O campo 'variant_id' do item #{idx} deve ser numérico.")
                    try:
                        vid_int = int(raw_vid)
                    except (ValueError, TypeError):
                        raise OrderValidationError(f"O campo 'variant_id' do item #{idx} deve ser numérico.")

                    cursor.execute(
                        """
                        SELECT pv.*, p.name AS product_name, p.is_active
                        FROM product_variants pv
                        JOIN products p ON pv.product_id = p.id
                        WHERE pv.id = ? AND p.store_id = ?
                        """,
                        (vid_int, store_id),
                    )
                    v_row = cursor.fetchone()
                elif sku_busca or ext_item_busca:
                    if sku_busca:
                        cursor.execute(
                            """
                            SELECT pv.*, p.name AS product_name, p.is_active
                            FROM product_variants pv
                            JOIN products p ON pv.product_id = p.id
                            WHERE UPPER(pv.sku) = ? AND p.store_id = ?
                            """,
                            (sku_busca, store_id),
                        )
                        v_row = cursor.fetchone()
                    if not v_row:
                        from app.models.channel_listing_model import ChannelListing
                        v_row = ChannelListing.resolver_variante_por_canal(
                            store_id=store_id,
                            channel=canal,
                            external_sku=sku_busca,
                            external_item_id=ext_item_busca,
                            cursor=cursor,
                        )
                else:
                    raise OrderValidationError(
                        f"Informe 'variant_id', 'sku' ou 'external_item_id' no item #{idx} do pedido."
                    )

                if not v_row:
                    ident = sku_busca or ext_item_busca or f"ID {raw_vid}"
                    raise OrderNotFoundError(
                        f"Variante/SKU '{ident}' não encontrada no catálogo desta loja."
                    )

                if not v_row["is_active"]:
                    raise OrderValidationError(
                        f"O produto '{v_row['product_name']}' (SKU '{v_row['sku']}') está pausado/inativo e não pode receber vendas."
                    )

                saldo_anterior = int(v_row["stock_quantity"])
                sku_oficial = v_row["sku"]

                if saldo_anterior < qtd:
                    raise InsufficientStockError(
                        f"Estoque insuficiente para o SKU '{sku_oficial}': saldo disponível de {saldo_anterior} un, "
                        f"mas o pedido solicitou {qtd} un.",
                        sku=sku_oficial,
                        available=saldo_anterior,
                        requested=qtd,
                    )

                cursor.execute(
                    """
                    UPDATE product_variants
                    SET stock_quantity = stock_quantity - ?
                    WHERE id = ? AND stock_quantity >= ?
                    """,
                    (qtd, v_row["id"], qtd),
                )
                if cursor.rowcount != 1:
                    raise InsufficientStockError(
                        f"Conflito de concorrência ao reservar estoque do SKU '{sku_oficial}'.",
                        sku=sku_oficial,
                        available=saldo_anterior,
                        requested=qtd,
                    )

                novo_saldo = saldo_anterior - qtd

                preco_informado = raw_item.get("unit_price")
                if preco_informado is not None and str(preco_informado).strip() != "":
                    try:
                        preco_unitario = parse_float_finito(
                            preco_informado,
                            nome_campo=f"preço unitário do SKU '{sku_oficial}'",
                            permitir_zero=True,
                        )
                    except ValueError as ve:
                        raise OrderValidationError(str(ve))
                else:
                    preco_unitario = round(float(v_row["price"]), 2)

                subtotal_item = round(preco_unitario * qtd, 2)
                total_pedido = round(total_pedido + subtotal_item, 2)

                itens_preparados.append(
                    OrderItem(
                        variant_id=v_row["id"],
                        sku_snapshot=sku_oficial,
                        product_name_snapshot=v_row["product_name"],
                        variant_name_snapshot=v_row["variant_name"] or "Padrão",
                        quantity=qtd,
                        unit_price=preco_unitario,
                        subtotal=subtotal_item,
                    )
                )

                movimentos_preparados.append(
                    StockMovement(
                        variant_id=v_row["id"],
                        user_id=user_id,
                        movement_type="saida",
                        quantity=qtd,
                        previous_stock=saldo_anterior,
                        resulting_stock=novo_saldo,
                        reason=f"Venda {canal_nome} #{codigo_externo} ({origem_label})",
                        created_at=agora,
                    )
                )

            # 3. Gravação do cabeçalho do pedido
            cursor.execute(
                """
                INSERT INTO orders (
                    store_id, external_order_id, channel, status,
                    customer_name, customer_document, total_amount,
                    notes, created_by, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    store_id,
                    codigo_externo,
                    canal,
                    status_limpo,
                    cliente,
                    customer_document.strip() if customer_document else None,
                    total_pedido,
                    notes.strip() if notes else None,
                    user_id,
                    agora,
                    agora,
                ),
            )
            novo_order_id = cursor.lastrowid

            # 4. Gravação dos itens do pedido
            for item in itens_preparados:
                item.order_id = novo_order_id
                cursor.execute(
                    """
                    INSERT INTO order_items (
                        order_id, variant_id, sku_snapshot,
                        product_name_snapshot, variant_name_snapshot,
                        quantity, unit_price, subtotal
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        novo_order_id,
                        item.variant_id,
                        item.sku_snapshot,
                        item.product_name_snapshot,
                        item.variant_name_snapshot,
                        item.quantity,
                        item.unit_price,
                        item.subtotal,
                    ),
                )
                item.id = cursor.lastrowid

            # 5. Registro imutável no livro de auditoria de estoque (stock_movements) + outbox multicanal
            from app.services.sync_engine import SyncEngine
            variantes_afetadas = set()
            for mov in movimentos_preparados:
                mov.salvar(cursor=cursor)
                variantes_afetadas.add(mov.variant_id)

            for vid_sync in variantes_afetadas:
                SyncEngine.enfileirar_propagacao_variante(
                    store_id=store_id,
                    variant_id=vid_sync,
                    trigger_source=f"order:{canal}:{codigo_externo}",
                    exclude_channel=canal,
                    cursor=cursor,
                )

            pedido_criado = cls.buscar_por_id(novo_order_id, store_id, cursor=cursor)

        from app.services.sync_engine import SyncEngine
        SyncEngine.disparar_se_auto(store_id)
        return pedido_criado, True

    @classmethod
    def atualizar_status(cls, order_id: int, store_id: int, novo_status: str, user_id: int = None):
        """
        Atualiza o status operacional do pedido em transação BEGIN IMMEDIATE.
        Em caso de cancelamento, devolve atomicamente as unidades ao estoque físico
        e grava a entrada correspondente em stock_movements.
        """
        status_limpo = (novo_status or "").strip().lower()
        if status_limpo not in VALID_STATUSES:
            return False, "Status de pedido inválido."

        agora = utc_now_str()

        with DatabaseConnection(immediate=True) as conn:
            cursor = conn.cursor()
            pedido = cls.buscar_por_id(order_id, store_id, cursor=cursor)
            if not pedido:
                return False, "Pedido não encontrado nesta loja."

            if pedido.status == "cancelado" and status_limpo != "cancelado":
                return (
                    False,
                    "Pedidos cancelados já tiveram o saldo estornado e não podem ser reabertos.",
                )

            if pedido.status == status_limpo:
                return True, f"O pedido #{pedido.external_order_id} já está com status '{pedido.status_label}'."

            # Máquina de estados logística: impede regressão de etapas já concluídas ou cancelamento pós-entrega
            transicoes_permitidas = {
                "pago": {"separacao", "enviado", "entregue", "cancelado"},
                "separacao": {"enviado", "entregue", "cancelado"},
                "enviado": {"entregue", "cancelado"},
                "entregue": set(),
                "cancelado": set(),
            }
            if status_limpo not in transicoes_permitidas.get(pedido.status, set()):
                return (
                    False,
                    f"Transição de status não permitida: não é possível alterar o pedido #{pedido.external_order_id} "
                    f"de '{pedido.status_label}' para '{VALID_STATUSES[status_limpo]}'.",
                )

            if status_limpo == "cancelado" and pedido.status != "cancelado":
                for item in pedido.items:
                    if not item.variant_id:
                        continue

                    cursor.execute(
                        """
                        SELECT pv.id, pv.stock_quantity
                        FROM product_variants pv
                        JOIN products p ON pv.product_id = p.id
                        WHERE pv.id = ? AND p.store_id = ?
                        """,
                        (item.variant_id, store_id),
                    )
                    v_row = cursor.fetchone()
                    if not v_row:
                        continue

                    saldo_anterior = int(v_row["stock_quantity"])
                    novo_saldo = saldo_anterior + item.quantity

                    cursor.execute(
                        "UPDATE product_variants SET stock_quantity = stock_quantity + ? WHERE id = ?",
                        (item.quantity, v_row["id"]),
                    )

                    StockMovement(
                        variant_id=v_row["id"],
                        user_id=user_id,
                        movement_type="entrada",
                        quantity=item.quantity,
                        previous_stock=saldo_anterior,
                        resulting_stock=novo_saldo,
                        reason=f"Estorno Cancelamento {pedido.channel_label} #{pedido.external_order_id}",
                        created_at=agora,
                    ).salvar(cursor=cursor)

                    from app.services.sync_engine import SyncEngine
                    SyncEngine.enfileirar_propagacao_variante(
                        store_id=store_id,
                        variant_id=v_row["id"],
                        trigger_source=f"order_cancel:{pedido.external_order_id}",
                        exclude_channel=None,
                        cursor=cursor,
                    )

            cursor.execute(
                "UPDATE orders SET status = ?, updated_at = ? WHERE id = ? AND store_id = ?",
                (status_limpo, agora, order_id, store_id),
            )

        if status_limpo == "cancelado":
            from app.services.sync_engine import SyncEngine
            SyncEngine.disparar_se_auto(store_id)
            return (
                True,
                f"Pedido #{pedido.external_order_id} cancelado e estoque estornado automaticamente com rastreabilidade!",
            )

        return (
            True,
            f"Status do pedido #{pedido.external_order_id} atualizado para '{VALID_STATUSES[status_limpo]}'.",
        )

    @classmethod
    def _construir_filtros(cls, store_id: int, busca: str = None, channel: str = None, status: str = None):
        sql_where = " WHERE o.store_id = ?"
        params = [store_id]

        if busca:
            sql_where += """
                AND (
                    o.external_order_id LIKE ? ESCAPE '\\'
                    OR o.customer_name LIKE ? ESCAPE '\\'
                    OR EXISTS (
                        SELECT 1 FROM order_items oi_f
                        WHERE oi_f.order_id = o.id
                          AND (
                              oi_f.sku_snapshot LIKE ? ESCAPE '\\'
                              OR oi_f.product_name_snapshot LIKE ? ESCAPE '\\'
                          )
                    )
                )
            """
            termo = f"%{escapar_like(busca.strip())}%"
            params.extend([termo, termo, termo, termo])

        if channel and channel in VALID_CHANNELS:
            sql_where += " AND o.channel = ?"
            params.append(channel)

        if status and status in VALID_STATUSES:
            sql_where += " AND o.status = ?"
            params.append(status)

        return sql_where, params

    @classmethod
    def contar_por_loja(cls, store_id: int, busca: str = None, channel: str = None, status: str = None) -> int:
        with DatabaseConnection() as conn:
            cursor = conn.cursor()
            sql_where, params = cls._construir_filtros(store_id, busca, channel, status)
            cursor.execute(f"SELECT COUNT(*) AS total FROM orders o {sql_where}", tuple(params))
            row = cursor.fetchone()
            return row["total"] if row else 0

    @classmethod
    def listar_por_loja(
        cls,
        store_id: int,
        busca: str = None,
        channel: str = None,
        status: str = None,
        limite: int = 15,
        offset: int = 0,
    ) -> list:
        with DatabaseConnection() as conn:
            cursor = conn.cursor()
            sql_where, params = cls._construir_filtros(store_id, busca, channel, status)
            query = f"""
                SELECT o.*, u.name AS creator_name
                FROM orders o
                LEFT JOIN users u ON o.created_by = u.id
                {sql_where}
                ORDER BY o.id DESC
                LIMIT ? OFFSET ?
            """
            params.extend([limite, offset])
            cursor.execute(query, tuple(params))
            rows = cursor.fetchall()
            if not rows:
                return []

            order_ids = [r["id"] for r in rows]
            itens_map = cls._carregar_itens_em_lote(cursor, order_ids)
            return [cls._montar_pedido(r, itens_map.get(r["id"], [])) for r in rows]

    @classmethod
    def obter_metricas_pedidos(cls, store_id: int) -> dict:
        with DatabaseConnection() as conn:
            cursor = conn.cursor()

            cursor.execute(
                """
                SELECT
                    COUNT(*) AS total_pedidos,
                    SUM(CASE WHEN status != 'cancelado' THEN 1 ELSE 0 END) AS pedidos_ativos,
                    SUM(CASE WHEN status = 'cancelado' THEN 1 ELSE 0 END) AS pedidos_cancelados,
                    SUM(CASE WHEN status IN ('pago', 'separacao') THEN 1 ELSE 0 END) AS aguardando_envio,
                    COALESCE(SUM(CASE WHEN status != 'cancelado' THEN total_amount ELSE 0 END), 0.0) AS receita_confirmada
                FROM orders
                WHERE store_id = ?
                """,
                (store_id,),
            )
            resumo = cursor.fetchone()

            cursor.execute(
                """
                SELECT COALESCE(SUM(oi.quantity), 0) AS pecas_vendidas
                FROM order_items oi
                JOIN orders o ON oi.order_id = o.id
                WHERE o.store_id = ? AND o.status != 'cancelado'
                """,
                (store_id,),
            )
            pecas_row = cursor.fetchone()

            cursor.execute(
                """
                SELECT
                    channel,
                    COUNT(*) AS qtd,
                    COALESCE(SUM(total_amount), 0.0) AS total
                FROM orders
                WHERE store_id = ? AND status != 'cancelado'
                GROUP BY channel
                """,
                (store_id,),
            )
            por_canal = {
                ch: {"label": label, "qtd": 0, "total": 0.0}
                for ch, label in VALID_CHANNELS.items()
            }
            for r in cursor.fetchall():
                ch = r["channel"]
                if ch in por_canal:
                    por_canal[ch]["qtd"] = r["qtd"]
                    por_canal[ch]["total"] = round(float(r["total"]), 2)

            canal_lider = None
            maior_qtd = 0
            for ch, dados in por_canal.items():
                if dados["qtd"] > maior_qtd:
                    maior_qtd = dados["qtd"]
                    canal_lider = dados["label"]

            return {
                "total_pedidos": resumo["total_pedidos"] or 0,
                "pedidos_ativos": resumo["pedidos_ativos"] or 0,
                "pedidos_cancelados": resumo["pedidos_cancelados"] or 0,
                "aguardando_envio": resumo["aguardando_envio"] or 0,
                "receita_confirmada": round(float(resumo["receita_confirmada"] or 0.0), 2),
                "pecas_vendidas": pecas_row["pecas_vendidas"] if pecas_row else 0,
                "por_canal": por_canal,
                "canal_lider": canal_lider or "—",
            }

    @classmethod
    def listar_variantes_para_venda(cls, store_id: int) -> list:
        """
        Lista as variantes de produtos ativos da loja para alimentar o Simulador
        de Vendas Multicanal no painel com saldo e preço atualizados.
        """
        with DatabaseConnection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT
                    pv.id,
                    pv.sku,
                    pv.variant_name,
                    pv.price,
                    pv.stock_quantity,
                    pv.min_stock,
                    pv.image_url,
                    p.name AS product_name
                FROM product_variants pv
                JOIN products p ON pv.product_id = p.id
                WHERE p.store_id = ? AND p.is_active = 1
                ORDER BY p.name ASC, pv.variant_name ASC
                """,
                (store_id,),
            )
            variantes = []
            for r in cursor.fetchall():
                v_name = r["variant_name"] or "Padrão"
                display_name = (
                    f"{r['product_name']} - {v_name}"
                    if v_name != "Padrão"
                    else r["product_name"]
                )
                variantes.append(
                    {
                        "id": r["id"],
                        "sku": r["sku"],
                        "product_name": r["product_name"],
                        "variant_name": v_name,
                        "display_name": display_name,
                        "price": round(float(r["price"]), 2),
                        "stock_quantity": int(r["stock_quantity"]),
                        "min_stock": int(r["min_stock"]),
                        "image_url": r["image_url"],
                    }
                )
            return variantes
