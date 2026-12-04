import os
import re
import tempfile
import unittest
from werkzeug.security import generate_password_hash

from config import Config


class DashboardAnalyticsTestSuite(unittest.TestCase):
    def setUp(self):
        fd, self.temp_db = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        self._prev_db = Config.DATABASE
        Config.DATABASE = self.temp_db

        from app import create_app
        self.app = create_app()
        self.app.config["TESTING"] = True

    def tearDown(self):
        Config.DATABASE = self._prev_db
        for ext in ("", "-wal", "-shm"):
            p = self.temp_db + ext
            if os.path.exists(p):
                try:
                    os.remove(p)
                except OSError:
                    pass

    def _seed_catalog(self, store_id: int = 1):
        from app.database import DatabaseConnection
        with DatabaseConnection(immediate=True) as conn:
            c = conn.cursor()
            c.execute("SELECT id FROM categories WHERE store_id = ? LIMIT 1", (store_id,))
            cat_row = c.fetchone()
            cat_id = cat_row["id"] if cat_row else None

            c.execute(
                "INSERT INTO products (store_id, category_id, name, is_active, created_at) VALUES (?, ?, 'Tênis Pro', 1, '2026-11-29 10:00:00')",
                (store_id, cat_id),
            )
            p1 = c.lastrowid

            # v_fast: alto giro e estoque baixo (vai cair em ruptura crítica)
            c.execute(
                """
                INSERT INTO product_variants (product_id, sku, variant_name, cost_price, price, stock_quantity, min_stock, created_at)
                VALUES (?, ?, '40', 100.0, 250.0, 6, 4, '2026-11-29 10:00:00')
                """,
                (p1, f"FAST-{store_id}"),
            )
            v_fast = c.lastrowid

            # v_mid: giro intermediário
            c.execute(
                """
                INSERT INTO product_variants (product_id, sku, variant_name, cost_price, price, stock_quantity, min_stock, created_at)
                VALUES (?, ?, '42', 80.0, 150.0, 20, 3, '2026-11-29 10:00:00')
                """,
                (p1, f"MID-{store_id}"),
            )
            v_mid = c.lastrowid

            # v_dead: sem nenhuma venda (dead stock)
            c.execute(
                """
                INSERT INTO product_variants (product_id, sku, variant_name, cost_price, price, stock_quantity, min_stock, created_at)
                VALUES (?, ?, '44', 90.0, 180.0, 15, 2, '2026-11-29 10:00:00')
                """,
                (p1, f"DEAD-{store_id}"),
            )
            v_dead = c.lastrowid

            return v_fast, v_mid, v_dead

    def test_01_daily_series_funnel_and_canceled_exclusion(self):
        from app.models.order_model import Order
        from app.services.analytics_service import AnalyticsService

        v_fast, v_mid, _ = self._seed_catalog(1)

        # Venda confirmada de 2 * 250 = 500
        Order.criar_pedido_com_baixa(
            1, "shopee", "Cliente 1", [{"variant_id": v_fast, "quantity": 2}], external_order_id="SHP-OK"
        )
        # Venda que será cancelada (não pode entrar na receita nem em unidades vendidas)
        ped_canc, _ = Order.criar_pedido_com_baixa(
            1, "amazon", "Cliente 2", [{"variant_id": v_mid, "quantity": 3}], external_order_id="AMZ-CANC"
        )
        Order.atualizar_status(ped_canc.id, 1, "cancelado", user_id=1)

        data_7d = AnalyticsService.obter_painel_completo(1, days=7, channel="all", is_gestor=True)
        self.assertEqual(len(data_7d["daily_series"]), 7)
        self.assertEqual(data_7d["summary"]["pedidos_confirmados"], 1)
        self.assertEqual(data_7d["summary"]["pedidos_cancelados"], 1)
        self.assertEqual(data_7d["summary"]["receita_periodo"], 500.0)
        self.assertEqual(data_7d["summary"]["pecas_vendidas"], 2)
        self.assertEqual(data_7d["summary"]["taxa_cancelamento_pct"], 50.0)

        funnel_map = {f["status"]: f["count"] for f in data_7d["funnel"]}
        self.assertEqual(funnel_map["pago"], 1)
        self.assertEqual(funnel_map["cancelado"], 1)

    def test_02_rupture_forecast_coverage_days_and_suggested_restock(self):
        from app.models.order_model import Order
        from app.services.analytics_service import AnalyticsService

        v_fast, _, _ = self._seed_catalog(1)
        # Vende 5 un (sobra 1 un em estoque; velocidade 30d = 5/30 = 0.1667 un/dia -> cobertura = floor(1 / 0.1667) = 6 dias -> critical!)
        Order.criar_pedido_com_baixa(
            1, "mercadolivre", "Cliente Giro", [{"variant_id": v_fast, "quantity": 5}], external_order_id="MLB-VEL"
        )

        res = AnalyticsService.obter_painel_completo(1, days=30, channel="all", is_gestor=True)
        rupturas = res["inventory"]["rupture_risk"]
        alvo = next((x for x in rupturas if x["sku"] == "FAST-1"), None)
        self.assertIsNotNone(alvo)
        self.assertEqual(alvo["stock_quantity"], 1)
        self.assertEqual(alvo["coverage_days"], 6)
        self.assertEqual(alvo["urgency"], "critical")
        self.assertGreaterEqual(alvo["suggested_restock"], 8)  # ceil(5) + min_stock(4) - stock(1) = 8

    def test_03_abc_curve_dead_stock_and_categories_3d_feed(self):
        from app.models.order_model import Order
        from app.services.analytics_service import AnalyticsService

        v_fast, v_mid, _ = self._seed_catalog(1)
        # FAST-1 gera 4 * 250 = 1000 (~87%), MID-1 gera 1 * 150 = 150 (~13%), DEAD-1 gera 0
        Order.criar_pedido_com_baixa(
            1, "shopee", "Comprador A", [{"variant_id": v_fast, "quantity": 4}], external_order_id="ABC-1"
        )
        Order.criar_pedido_com_baixa(
            1, "tiktok", "Comprador B", [{"variant_id": v_mid, "quantity": 1}], external_order_id="ABC-2"
        )

        res = AnalyticsService.obter_painel_completo(1, days=30, channel="all", is_gestor=True)
        abc_map = {x["sku"]: x["abc_class"] for x in res["inventory"]["abc_curve"]}
        self.assertEqual(abc_map["FAST-1"], "A")
        self.assertEqual(abc_map["MID-1"], "B")
        self.assertEqual(abc_map["DEAD-1"], "C")

        dead_skus = [x["sku"] for x in res["inventory"]["dead_stock"]]
        self.assertIn("DEAD-1", dead_skus)
        self.assertNotIn("FAST-1", dead_skus)

        self.assertGreaterEqual(len(res["categories"]), 1)
        total_sold_cats = sum(c["sold_units"] for c in res["categories"])
        self.assertEqual(total_sold_cats, 5)

    def test_04_multitenant_isolation_and_alphabetical_channels(self):
        from app.models.store_model import Store
        from app.models.order_model import Order
        from app.services.analytics_service import AnalyticsService

        v1, _, _ = self._seed_catalog(1)
        loja2 = Store(name="Loja 2 Analytics").salvar()
        v2, _, _ = self._seed_catalog(loja2.id)

        Order.criar_pedido_com_baixa(1, "shopee", "C1", [{"variant_id": v1, "quantity": 1}], external_order_id="L1-ORD")
        Order.criar_pedido_com_baixa(loja2.id, "amazon", "C2", [{"variant_id": v2, "quantity": 3}], external_order_id="L2-ORD")

        r1 = AnalyticsService.obter_painel_completo(1, days=30, channel="all", is_gestor=True)
        self.assertEqual(r1["summary"]["receita_periodo"], 250.0)
        self.assertEqual(
            [c["code"] for c in r1["channels"]],
            ["aliexpress", "amazon", "mercadolivre", "shein", "shopee", "tiktok"],
        )

    def test_05_rbac_defense_in_depth_html_and_api_json(self):
        from app.database import DatabaseConnection
        from app.models.order_model import Order

        v_fast, _, _ = self._seed_catalog(1)
        Order.criar_pedido_com_baixa(
            1, "shopee", "Cliente RBAC", [{"variant_id": v_fast, "quantity": 2}], external_order_id="RBAC-ORD"
        )

        with DatabaseConnection(immediate=True) as conn:
            conn.cursor().execute(
                """
                INSERT INTO users (store_id, name, email, password_hash, role, created_at)
                VALUES (1, 'Operador Dash', 'opdash@shopee.com', ?, 'operator', '2026-11-29 10:00:00')
                """,
                (generate_password_hash("op1234"),),
            )

        # 1) Testa como Operador
        op_client = self.app.test_client()
        login_html = op_client.get("/auth/login").get_data(as_text=True)
        csrf_op = re.search(r'name="csrf_token"[^>]*value="([^"]+)"', login_html).group(1)
        op_client.post("/auth/login", data={"csrf_token": csrf_op, "email": "opdash@shopee.com", "password": "op1234"})

        r_op_welcome = op_client.get("/welcome")
        self.assertEqual(r_op_welcome.status_code, 200)

        r_op_api = op_client.get("/api/dashboard/metrics?days=30&channel=all")
        self.assertEqual(r_op_api.status_code, 200)
        op_data = r_op_api.get_json()["data"]
        self.assertFalse(op_data["is_gestor"])
        self.assertEqual(op_data["summary"]["receita_periodo"], 0.0)
        self.assertEqual(op_data["summary"]["valor_estoque"], 0.0)
        self.assertEqual(op_data["summary"]["lucro_projetado"], 0.0)
        self.assertTrue(all(c["revenue"] == 0.0 for c in op_data["channels"]))
        self.assertTrue(all(d["tied_capital"] == 0.0 for d in op_data["inventory"]["dead_stock"]))

        # 2) Testa como Owner (verifica dados financeiros + presença dos 2 palcos 3D no HTML)
        own_client = self.app.test_client()
        login_html2 = own_client.get("/auth/login").get_data(as_text=True)
        csrf_own = re.search(r'name="csrf_token"[^>]*value="([^"]+)"', login_html2).group(1)
        own_client.post("/auth/login", data={"csrf_token": csrf_own, "email": "admin@shopee.com", "password": "admin123"})

        r_own_welcome = own_client.get("/welcome")
        self.assertEqual(r_own_welcome.status_code, 200)
        html = r_own_welcome.get_data(as_text=True)
        self.assertIn("dash-hub-3d-canvas", html)
        self.assertIn("dash-cat-3d-canvas", html)
        self.assertIn("dashboard-3d.js", html)
        self.assertIn("dashboard.js", html)

        r_own_api = own_client.get("/api/dashboard/metrics?days=30&channel=shopee")
        self.assertEqual(r_own_api.status_code, 200)
        own_data = r_own_api.get_json()["data"]
        self.assertTrue(own_data["is_gestor"])
        self.assertEqual(own_data["summary"]["receita_periodo"], 500.0)


if __name__ == "__main__":
    unittest.main()
