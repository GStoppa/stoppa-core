import math
from datetime import timedelta
from app.database import DatabaseConnection
from app.models.channel_connection_model import ORDERED_CHANNELS, VALID_CHANNEL_MAP
from app.utils.helpers import utc_now

VALID_PERIODS = (7, 30, 90)


class AnalyticsService:
    """
    Camada analítica e de inteligência de estoque do Stoppa Core:
    - Séries temporais diárias por período (7/30/90 dias) e por marketplace
    - Performance multicanal nos 6 canais em ordem alfabética
    - Funil operacional de expedição e giro por categoria (alimentando barras 3D)
    - Previsão de ruptura (dias restantes), sugestão de reposição, Curva ABC e estoque parado
    - Defesa em profundidade RBAC (omite métricas financeiras quando is_gestor=False)
    """

    @staticmethod
    def normalizar_filtros(days=30, channel="all") -> tuple[int, str]:
        try:
            d = int(days)
        except (ValueError, TypeError):
            d = 30
        if d not in VALID_PERIODS:
            d = 30

        ch = (channel or "all").strip().lower()
        if ch != "all" and ch not in VALID_CHANNEL_MAP:
            ch = "all"
        return d, ch

    @classmethod
    def obter_painel_completo(
        cls,
        store_id: int,
        days: int = 30,
        channel: str = "all",
        is_gestor: bool = True,
    ) -> dict:
        days, channel = cls.normalizar_filtros(days, channel)
        hoje = utc_now().replace(hour=23, minute=59, second=59, microsecond=0)
        inicio_dt = (hoje - timedelta(days=days - 1)).replace(hour=0, minute=0, second=0)
        inicio_str = inicio_dt.strftime("%Y-%m-%d %H:%M:%S")

        # Janela mínima de 30 dias para velocidade de giro / ruptura mais estável
        janela_giro_dias = max(days, 30)
        inicio_giro_dt = (hoje - timedelta(days=janela_giro_dias - 1)).replace(hour=0, minute=0, second=0)
        inicio_giro_str = inicio_giro_dt.strftime("%Y-%m-%d %H:%M:%S")

        with DatabaseConnection() as conn:
            cursor = conn.cursor()

            # -----------------------------------------------------------------
            # 1. KPIs Físicos e Patrimoniais do Catálogo Ativo
            # -----------------------------------------------------------------
            cursor.execute(
                "SELECT COUNT(*) AS total FROM products WHERE store_id = ? AND is_active = 1",
                (store_id,),
            )
            total_produtos = int(cursor.fetchone()["total"] or 0)

            cursor.execute(
                """
                SELECT
                    COUNT(pv.id) AS total_variacoes,
                    COALESCE(SUM(pv.stock_quantity), 0) AS total_unidades,
                    COALESCE(SUM(CASE WHEN pv.stock_quantity > 0 AND pv.stock_quantity <= pv.min_stock THEN 1 ELSE 0 END), 0) AS baixo_estoque,
                    COALESCE(SUM(CASE WHEN pv.stock_quantity = 0 THEN 1 ELSE 0 END), 0) AS esgotados,
                    COALESCE(SUM(pv.stock_quantity * pv.price), 0.0) AS valor_estoque,
                    COALESCE(SUM(pv.stock_quantity * pv.cost_price), 0.0) AS custo_estoque
                FROM product_variants pv
                JOIN products p ON pv.product_id = p.id
                WHERE p.store_id = ? AND p.is_active = 1
                """,
                (store_id,),
            )
            cat_row = cursor.fetchone()
            total_variacoes = int(cat_row["total_variacoes"] or 0)
            total_unidades = int(cat_row["total_unidades"] or 0)
            baixo_estoque = int(cat_row["baixo_estoque"] or 0)
            esgotados = int(cat_row["esgotados"] or 0)
            valor_estoque = round(float(cat_row["valor_estoque"] or 0.0), 2)
            custo_estoque = round(float(cat_row["custo_estoque"] or 0.0), 2)
            lucro_projetado = round(valor_estoque - custo_estoque, 2)
            margem_geral = (
                round(((valor_estoque - custo_estoque) / valor_estoque) * 100.0, 2)
                if valor_estoque > 0
                else 0.0
            )

            # -----------------------------------------------------------------
            # 2. Pedidos no Período e Série Temporal Diária
            # -----------------------------------------------------------------
            filtro_canal_sql = ""
            params_periodo = [store_id, inicio_str]
            if channel != "all":
                filtro_canal_sql = " AND o.channel = ?"
                params_periodo.append(channel)

            cursor.execute(
                f"""
                SELECT
                    o.id,
                    o.channel,
                    o.status,
                    o.total_amount,
                    SUBSTR(o.created_at, 1, 10) AS dia,
                    COALESCE((SELECT SUM(oi.quantity) FROM order_items oi WHERE oi.order_id = o.id), 0) AS unidades
                FROM orders o
                WHERE o.store_id = ? AND o.created_at >= ? {filtro_canal_sql}
                ORDER BY o.created_at ASC
                """,
                tuple(params_periodo),
            )
            orders_rows = cursor.fetchall()

            mapa_dias = {}
            for offset in range(days):
                d_cur = inicio_dt + timedelta(days=offset)
                chave = d_cur.strftime("%Y-%m-%d")
                mapa_dias[chave] = {
                    "date": chave,
                    "label": d_cur.strftime("%d/%m"),
                    "orders": 0,
                    "units": 0,
                    "canceled": 0,
                    "revenue": 0.0,
                }

            funil_contagem = {
                "pago": 0,
                "separacao": 0,
                "enviado": 0,
                "entregue": 0,
                "cancelado": 0,
            }
            pedidos_confirmados = 0
            pedidos_cancelados = 0
            pecas_vendidas = 0
            receita_periodo = 0.0

            for r in orders_rows:
                st = r["status"]
                if st in funil_contagem:
                    funil_contagem[st] += 1
                dia = r["dia"]
                bucket = mapa_dias.get(dia)

                if st == "cancelado":
                    pedidos_cancelados += 1
                    if bucket:
                        bucket["canceled"] += 1
                else:
                    pedidos_confirmados += 1
                    un = int(r["unidades"] or 0)
                    val = float(r["total_amount"] or 0.0)
                    pecas_vendidas += un
                    receita_periodo = round(receita_periodo + val, 2)
                    if bucket:
                        bucket["orders"] += 1
                        bucket["units"] += un
                        bucket["revenue"] = round(bucket["revenue"] + val, 2)

            total_pedidos_bruto = pedidos_confirmados + pedidos_cancelados
            taxa_cancelamento_pct = (
                round((pedidos_cancelados / total_pedidos_bruto) * 100.0, 1)
                if total_pedidos_bruto > 0
                else 0.0
            )
            ticket_medio = (
                round(receita_periodo / pedidos_confirmados, 2)
                if pedidos_confirmados > 0
                else 0.0
            )

            daily_series = list(mapa_dias.values())
            if not is_gestor:
                for item in daily_series:
                    item["revenue"] = 0.0

            funnel_labels = [
                ("pago", "Pago"),
                ("separacao", "Em Separação"),
                ("enviado", "Enviado"),
                ("entregue", "Entregue"),
                ("cancelado", "Cancelado"),
            ]
            funnel = [
                {
                    "status": code,
                    "label": label,
                    "count": funil_contagem[code],
                    "pct": round((funil_contagem[code] / total_pedidos_bruto) * 100.0, 1)
                    if total_pedidos_bruto > 0
                    else 0.0,
                }
                for code, label in funnel_labels
            ]

            # -----------------------------------------------------------------
            # 3. Performance nos 6 Marketplaces (sempre todos os 6 para o Palco 3D)
            # -----------------------------------------------------------------
            cursor.execute(
                """
                SELECT
                    o.channel,
                    COUNT(o.id) AS orders_count,
                    COALESCE(SUM(o.total_amount), 0.0) AS revenue,
                    COALESCE(SUM((SELECT SUM(oi.quantity) FROM order_items oi WHERE oi.order_id = o.id)), 0) AS units
                FROM orders o
                WHERE o.store_id = ? AND o.created_at >= ? AND o.status != 'cancelado'
                GROUP BY o.channel
                """,
                (store_id, inicio_str),
            )
            vendas_por_canal = {r["channel"]: r for r in cursor.fetchall()}

            cursor.execute(
                "SELECT channel, mode, status FROM channel_connections WHERE store_id = ?",
                (store_id,),
            )
            conns_map = {r["channel"]: r for r in cursor.fetchall()}

            cursor.execute(
                """
                SELECT channel,
                       COUNT(*) AS mapped,
                       COALESCE(SUM(CASE WHEN drift_detected = 1 THEN 1 ELSE 0 END), 0) AS drifted
                FROM channel_listings
                WHERE store_id = ?
                GROUP BY channel
                """,
                (store_id,),
            )
            listings_map = {r["channel"]: r for r in cursor.fetchall()}

            total_rev_all = sum(float(r["revenue"] or 0.0) for r in vendas_por_canal.values())
            total_units_all = sum(int(r["units"] or 0) for r in vendas_por_canal.values())

            channels_data = []
            for code, name in ORDERED_CHANNELS:
                vr = vendas_por_canal.get(code)
                cr = conns_map.get(code)
                lr = listings_map.get(code)

                ord_c = int(vr["orders_count"] or 0) if vr else 0
                uni_c = int(vr["units"] or 0) if vr else 0
                rev_c = round(float(vr["revenue"] or 0.0), 2) if vr else 0.0
                avg_t = round(rev_c / ord_c, 2) if ord_c > 0 else 0.0

                if is_gestor and total_rev_all > 0:
                    share = round((rev_c / total_rev_all) * 100.0, 1)
                elif total_units_all > 0:
                    share = round((uni_c / total_units_all) * 100.0, 1)
                else:
                    share = 0.0

                conn_status = cr["status"] if cr else "disconnected"
                conn_mode = cr["mode"] if cr else "sandbox"
                mapped_skus = int(lr["mapped"] or 0) if lr else 0
                drifted_skus = int(lr["drifted"] or 0) if lr else 0

                if conn_status in ("error", "token_expired"):
                    health_state = "error"
                elif drifted_skus > 0:
                    health_state = "drift"
                elif conn_status == "connected":
                    health_state = "healthy"
                else:
                    health_state = "idle"

                channels_data.append(
                    {
                        "code": code,
                        "name": name,
                        "orders": ord_c,
                        "units": uni_c,
                        "share_pct": share,
                        "revenue": rev_c if is_gestor else 0.0,
                        "avg_ticket": avg_t if is_gestor else 0.0,
                        "conn_status": conn_status,
                        "mode": conn_mode,
                        "mapped_skus": mapped_skus,
                        "drifted_skus": drifted_skus,
                        "health_state": health_state,
                    }
                )

            # -----------------------------------------------------------------
            # 4. Giro e Estoque por Categoria (alimenta o Gráfico 3D de Categorias)
            # -----------------------------------------------------------------
            cursor.execute(
                """
                SELECT
                    COALESCE(c.id, 0) AS cat_id,
                    COALESCE(c.name, 'Sem Categoria') AS cat_name,
                    COUNT(DISTINCT p.id) AS products_count,
                    COUNT(DISTINCT pv.id) AS skus_count
                FROM products p
                LEFT JOIN categories c ON p.category_id = c.id
                LEFT JOIN product_variants pv ON pv.product_id = p.id
                WHERE p.store_id = ? AND p.is_active = 1
                GROUP BY COALESCE(c.id, 0), COALESCE(c.name, 'Sem Categoria')
                ORDER BY cat_name ASC
                """,
                (store_id,),
            )
            cat_base_rows = cursor.fetchall()

            # Agregação exata de estoque por categoria sem multiplicação por join de vendas
            cursor.execute(
                """
                SELECT
                    COALESCE(p.category_id, 0) AS cat_id,
                    COALESCE(SUM(pv.stock_quantity), 0) AS stock_units,
                    COALESCE(SUM(pv.stock_quantity * pv.price), 0.0) AS stock_value
                FROM product_variants pv
                JOIN products p ON pv.product_id = p.id
                WHERE p.store_id = ? AND p.is_active = 1
                GROUP BY COALESCE(p.category_id, 0)
                """,
                (store_id,),
            )
            cat_stock_map = {int(r["cat_id"]): r for r in cursor.fetchall()}

            # Inclui vendas históricas de produtos pausados ou variantes arquivadas para fechar 100% com o resumo
            cursor.execute(
                f"""
                SELECT
                    COALESCE(p.category_id, 0) AS cat_id,
                    COALESCE(c.name, CASE WHEN p.id IS NULL THEN 'Catálogo Arquivado' ELSE 'Sem Categoria' END) AS cat_name,
                    COALESCE(SUM(oi.quantity), 0) AS sold_units,
                    COALESCE(SUM(oi.subtotal), 0.0) AS sold_revenue
                FROM order_items oi
                JOIN orders o ON oi.order_id = o.id
                LEFT JOIN product_variants pv ON oi.variant_id = pv.id
                LEFT JOIN products p ON pv.product_id = p.id
                LEFT JOIN categories c ON p.category_id = c.id
                WHERE o.store_id = ? AND o.status != 'cancelado' AND o.created_at >= ? {filtro_canal_sql}
                GROUP BY COALESCE(p.category_id, 0)
                """,
                tuple(params_periodo),
            )
            cat_sales_map = {int(r["cat_id"]): r for r in cursor.fetchall()}

            categories_data = []
            seen_cat_ids = set()
            for cb in cat_base_rows:
                cid = int(cb["cat_id"])
                seen_cat_ids.add(cid)
                st_r = cat_stock_map.get(cid)
                sl_r = cat_sales_map.get(cid)
                categories_data.append(
                    {
                        "id": cid,
                        "name": cb["cat_name"],
                        "products_count": int(cb["products_count"] or 0),
                        "skus_count": int(cb["skus_count"] or 0),
                        "stock_units": int(st_r["stock_units"] or 0) if st_r else 0,
                        "sold_units": int(sl_r["sold_units"] or 0) if sl_r else 0,
                        "stock_value": round(float(st_r["stock_value"] or 0.0), 2) if (st_r and is_gestor) else 0.0,
                        "revenue": round(float(sl_r["sold_revenue"] or 0.0), 2) if (sl_r and is_gestor) else 0.0,
                    }
                )
            for cid, sl_r in cat_sales_map.items():
                if cid in seen_cat_ids:
                    continue
                categories_data.append(
                    {
                        "id": cid,
                        "name": sl_r["cat_name"],
                        "products_count": 0,
                        "skus_count": 0,
                        "stock_units": 0,
                        "sold_units": int(sl_r["sold_units"] or 0),
                        "stock_value": 0.0,
                        "revenue": round(float(sl_r["sold_revenue"] or 0.0), 2) if is_gestor else 0.0,
                    }
                )

            # -----------------------------------------------------------------
            # 5. Inteligência de Estoque: Ruptura, Reposição, Curva ABC & Parados
            # -----------------------------------------------------------------
            cursor.execute(
                """
                SELECT
                    pv.id,
                    pv.product_id,
                    pv.sku,
                    pv.variant_name,
                    pv.stock_quantity,
                    pv.min_stock,
                    pv.price,
                    pv.cost_price,
                    p.name AS product_name,
                    COALESCE(c.name, 'Sem Categoria') AS category_name
                FROM product_variants pv
                JOIN products p ON pv.product_id = p.id
                LEFT JOIN categories c ON p.category_id = c.id
                WHERE p.store_id = ? AND p.is_active = 1
                ORDER BY p.name ASC, pv.sku ASC
                """,
                (store_id,),
            )
            all_variants = cursor.fetchall()

            # Vendas no período selecionado (para ABC e Dead Stock)
            cursor.execute(
                f"""
                SELECT
                    oi.variant_id,
                    COALESCE(SUM(oi.quantity), 0) AS units_period,
                    COALESCE(SUM(oi.subtotal), 0.0) AS rev_period
                FROM order_items oi
                JOIN orders o ON oi.order_id = o.id
                WHERE o.store_id = ? AND o.status != 'cancelado' AND o.created_at >= ? {filtro_canal_sql}
                  AND oi.variant_id IS NOT NULL
                GROUP BY oi.variant_id
                """,
                tuple(params_periodo),
            )
            sales_period_map = {
                int(r["variant_id"]): {
                    "units_period": int(r["units_period"] or 0),
                    "rev_period": float(r["rev_period"] or 0.0),
                }
                for r in cursor.fetchall()
            }

            # Saídas na janela de giro (30+ dias) para previsão de ruptura realista
            params_giro = [store_id, inicio_giro_str]
            if channel != "all":
                params_giro.append(channel)
            cursor.execute(
                f"""
                SELECT
                    oi.variant_id,
                    COALESCE(SUM(oi.quantity), 0) AS units_velocity
                FROM order_items oi
                JOIN orders o ON oi.order_id = o.id
                WHERE o.store_id = ? AND o.status != 'cancelado' AND o.created_at >= ? {filtro_canal_sql}
                  AND oi.variant_id IS NOT NULL
                GROUP BY oi.variant_id
                """,
                tuple(params_giro),
            )
            velocity_map = {int(r["variant_id"]): int(r["units_velocity"] or 0) for r in cursor.fetchall()}

            # Incorpora saídas manuais de estoque (não originadas de pedidos) no giro e no filtro de Estoque Parado
            if channel == "all":
                cursor.execute(
                    """
                    SELECT
                        sm.variant_id,
                        COALESCE(SUM(sm.quantity), 0) AS manual_units
                    FROM stock_movements sm
                    JOIN product_variants pv ON sm.variant_id = pv.id
                    JOIN products p ON pv.product_id = p.id
                    WHERE p.store_id = ?
                      AND sm.movement_type = 'saida'
                      AND COALESCE(sm.reason, '') NOT LIKE 'Venda %'
                      AND sm.created_at >= ?
                    GROUP BY sm.variant_id
                    """,
                    (store_id, inicio_str),
                )
                for mr in cursor.fetchall():
                    m_vid = int(mr["variant_id"])
                    m_qty = int(mr["manual_units"] or 0)
                    if m_qty <= 0:
                        continue
                    atual = sales_period_map.setdefault(m_vid, {"units_period": 0, "rev_period": 0.0})
                    atual["units_period"] += m_qty

                cursor.execute(
                    """
                    SELECT
                        sm.variant_id,
                        COALESCE(SUM(sm.quantity), 0) AS manual_vel
                    FROM stock_movements sm
                    JOIN product_variants pv ON sm.variant_id = pv.id
                    JOIN products p ON pv.product_id = p.id
                    WHERE p.store_id = ?
                      AND sm.movement_type = 'saida'
                      AND COALESCE(sm.reason, '') NOT LIKE 'Venda %'
                      AND sm.created_at >= ?
                    GROUP BY sm.variant_id
                    """,
                    (store_id, inicio_giro_str),
                )
                for mr in cursor.fetchall():
                    m_vid = int(mr["variant_id"])
                    m_qty = int(mr["manual_vel"] or 0)
                    if m_qty > 0:
                        velocity_map[m_vid] = velocity_map.get(m_vid, 0) + m_qty

            skus_enriched = []
            for v in all_variants:
                vid = int(v["id"])
                stock = int(v["stock_quantity"] or 0)
                min_st = int(v["min_stock"] or 1)
                price = float(v["price"] or 0.0)
                cost = float(v["cost_price"] or 0.0)

                sp = sales_period_map.get(vid)
                sold_period = int(sp["units_period"] or 0) if sp else 0
                rev_period = round(float(sp["rev_period"] or 0.0), 2) if sp else 0.0

                sold_vel = velocity_map.get(vid, 0)
                avg_daily_raw = sold_vel / float(janela_giro_dias)

                if stock == 0:
                    coverage_days = 0
                elif avg_daily_raw > 0:
                    coverage_days = int(math.floor(round(stock / avg_daily_raw, 9)))
                else:
                    coverage_days = None

                if stock == 0 or (coverage_days is not None and coverage_days < 7):
                    urgency = "critical"
                elif stock <= min_st or (coverage_days is not None and coverage_days <= 15):
                    urgency = "warning"
                else:
                    urgency = "healthy"

                alvo_30d = math.ceil(round(avg_daily_raw * 30.0, 9)) + min_st
                if stock < min_st and alvo_30d <= stock:
                    alvo_30d = min_st * 2
                suggested_restock = max(0, int(alvo_30d - stock))

                display_name = (
                    f"{v['product_name']} - {v['variant_name']}"
                    if v["variant_name"] and v["variant_name"] != "Padrão"
                    else v["product_name"]
                )

                skus_enriched.append(
                    {
                        "variant_id": vid,
                        "product_id": int(v["product_id"]),
                        "sku": v["sku"],
                        "display_name": display_name,
                        "category_name": v["category_name"],
                        "stock_quantity": stock,
                        "min_stock": min_st,
                        "sold_units": sold_period,
                        "avg_daily_sales": round(avg_daily_raw, 2),
                        "coverage_days": coverage_days,
                        "urgency": urgency,
                        "suggested_restock": suggested_restock,
                        "revenue": rev_period if is_gestor else 0.0,
                        "tied_capital": round(stock * (cost if cost > 0 else price), 2) if is_gestor else 0.0,
                    }
                )

            # 5a. Risco de Ruptura
            urgency_rank = {"critical": 0, "warning": 1, "healthy": 2}
            rupture_risk = sorted(
                [item for item in skus_enriched if item["urgency"] in ("critical", "warning")],
                key=lambda x: (
                    urgency_rank[x["urgency"]],
                    x["coverage_days"] if x["coverage_days"] is not None else 9999,
                    x["stock_quantity"],
                ),
            )

            # 5b. Curva ABC (baseada em receita para gestor ou unidades para operador)
            metric_key = "revenue" if is_gestor else "sold_units"
            abc_candidates = sorted(
                skus_enriched,
                key=lambda x: (x[metric_key], x["sold_units"], x["stock_quantity"]),
                reverse=True,
            )
            total_abc_metric = sum(float(x[metric_key]) for x in abc_candidates)
            acumulado = 0.0
            abc_curve = []
            for item in abc_candidates:
                val = float(item[metric_key])
                share_item = round((val / total_abc_metric) * 100.0, 1) if total_abc_metric > 0 else 0.0
                prev_pct = (acumulado / total_abc_metric) * 100.0 if total_abc_metric > 0 else 100.0
                acumulado += val
                if val <= 0:
                    abc_class = "C"
                elif prev_pct < 80.0:
                    abc_class = "A"
                elif prev_pct < 95.0:
                    abc_class = "B"
                else:
                    abc_class = "C"
                copia = dict(item)
                copia["abc_class"] = abc_class
                copia["share_pct"] = share_item
                abc_curve.append(copia)

            # 5c. Estoque Parado (Dead Stock: stock > 0 e 0 vendas no período)
            dead_stock = sorted(
                [item for item in skus_enriched if item["stock_quantity"] > 0 and item["sold_units"] == 0],
                key=lambda x: (x["tied_capital"] if is_gestor else x["stock_quantity"], x["stock_quantity"]),
                reverse=True,
            )

            # -----------------------------------------------------------------
            # 6. Saúde Unificada do Motor de Sync
            # -----------------------------------------------------------------
            cursor.execute(
                """
                SELECT
                    SUM(CASE WHEN status = 'pending' THEN 1 ELSE 0 END) AS pending_jobs,
                    SUM(CASE WHEN status = 'dead_letter' THEN 1 ELSE 0 END) AS dead_letter_jobs,
                    COALESCE(SUM(coalesced_count), 0) AS coalesced_saved,
                    ROUND(COALESCE(AVG(CASE WHEN latency_ms > 0 THEN latency_ms END), 0), 0) AS avg_latency_ms
                FROM sync_jobs
                WHERE store_id = ?
                """,
                (store_id,),
            )
            sj = cursor.fetchone()

            sync_health = {
                "connected_channels": sum(1 for c in channels_data if c["conn_status"] == "connected"),
                "total_channels": len(ORDERED_CHANNELS),
                "mapped_listings": sum(c["mapped_skus"] for c in channels_data),
                "drifted_listings": sum(c["drifted_skus"] for c in channels_data),
                "pending_jobs": int(sj["pending_jobs"] or 0) if sj else 0,
                "dead_letter_jobs": int(sj["dead_letter_jobs"] or 0) if sj else 0,
                "coalesced_saved": int(sj["coalesced_saved"] or 0) if sj else 0,
                "avg_latency_ms": int(sj["avg_latency_ms"] or 0) if sj else 0,
            }

        summary = {
            "total_produtos": total_produtos,
            "total_variacoes": total_variacoes,
            "total_unidades": total_unidades,
            "baixo_estoque": baixo_estoque,
            "esgotados": esgotados,
            "pedidos_confirmados": pedidos_confirmados,
            "pedidos_cancelados": pedidos_cancelados,
            "pecas_vendidas": pecas_vendidas,
            "taxa_cancelamento_pct": taxa_cancelamento_pct,
            "ruptura_critica_count": sum(1 for x in rupture_risk if x["urgency"] == "critical"),
            "dead_stock_count": len(dead_stock),
            "valor_estoque": valor_estoque if is_gestor else 0.0,
            "custo_estoque": custo_estoque if is_gestor else 0.0,
            "lucro_projetado": lucro_projetado if is_gestor else 0.0,
            "margem_geral": margem_geral if is_gestor else 0.0,
            "receita_periodo": receita_periodo if is_gestor else 0.0,
            "ticket_medio": ticket_medio if is_gestor else 0.0,
        }

        return {
            "filters": {
                "days": days,
                "channel": channel,
                "channel_label": VALID_CHANNEL_MAP.get(channel, "Todos os 6 Canais"),
            },
            "is_gestor": bool(is_gestor),
            "summary": summary,
            "daily_series": daily_series,
            "channels": channels_data,
            "funnel": funnel,
            "categories": categories_data,
            "inventory": {
                "rupture_risk": rupture_risk[:25],
                "abc_curve": abc_curve[:25],
                "dead_stock": dead_stock[:25],
            },
            "sync_health": sync_health,
        }
