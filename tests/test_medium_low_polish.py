import io
import os
import re
import tempfile
import unittest
from werkzeug.datastructures import FileStorage

from config import Config


class MediumLowPolishTestSuite(unittest.TestCase):
    def setUp(self):
        fd, self.temp_db = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        self._prev_db = Config.DATABASE
        self._prev_auto = Config.SYNC_AUTO_DISPATCH
        Config.DATABASE = self.temp_db
        Config.SYNC_AUTO_DISPATCH = True

        from app.utils.helpers import rate_limiter
        rate_limiter.limpar()

        from app import create_app
        self.app = create_app()
        self.app.config["TESTING"] = True
        self.client = self.app.test_client()

    def tearDown(self):
        Config.DATABASE = self._prev_db
        Config.SYNC_AUTO_DISPATCH = self._prev_auto
        for ext in ("", "-wal", "-shm"):
            p = self.temp_db + ext
            if os.path.exists(p):
                try:
                    os.remove(p)
                except OSError:
                    pass

    def _get_csrf(self, client, path: str = "/auth/login") -> str:
        resp = client.get(path)
        self.assertEqual(resp.status_code, 200)
        html = resp.get_data(as_text=True)
        m = re.search(r'name="csrf_token"[^>]*value="([^"]+)"', html) or re.search(r'data-csrf="([^"]+)"', html)
        self.assertIsNotNone(m)
        return m.group(1)

    def _login(self, client, email: str = "admin@shopee.com", password: str = "admin123") -> str:
        csrf = self._get_csrf(client, "/auth/login")
        resp = client.post(
            "/auth/login",
            data={"csrf_token": csrf, "email": email, "password": password},
            follow_redirects=True,
        )
        self.assertEqual(resp.status_code, 200)
        return self._get_csrf(client, "/welcome")

    def _criar_produto(self, store_id: int = 1, sku: str = "SKU-MED-01", stock: int = 10, price: float = 100.0):
        from app.database import DatabaseConnection

        with DatabaseConnection(immediate=True) as conn:
            c = conn.cursor()
            c.execute(
                "INSERT INTO products (store_id, name, is_active, created_at) VALUES (?, 'Item Polimento', 1, '2026-11-29 15:00:00')",
                (store_id,),
            )
            pid = c.lastrowid
            c.execute(
                """
                INSERT INTO product_variants (product_id, sku, variant_name, price, cost_price, stock_quantity, min_stock, created_at)
                VALUES (?, ?, 'Padrão', ?, 40.0, ?, 2, '2026-11-29 15:00:00')
                """,
                (pid, sku, price, stock),
            )
            return pid, c.lastrowid

    def test_01_ptbr_thousands_vs_decimal_parsing(self):
        from app.utils.helpers import converter_numero, parse_float_finito

        self.assertEqual(converter_numero("1.000"), 1000.0)
        self.assertEqual(converter_numero("1.500"), 1500.0)
        self.assertEqual(converter_numero("1.200.000"), 1200000.0)
        self.assertEqual(converter_numero("1.234,56"), 1234.56)
        self.assertEqual(converter_numero("99.90"), 99.9)
        self.assertEqual(converter_numero("0.500"), 0.5)

        self.assertEqual(parse_float_finito("1.000"), 1000.0)
        self.assertEqual(parse_float_finito("1.500"), 1500.0)
        self.assertEqual(parse_float_finito("2.345,67"), 2345.67)
        self.assertEqual(parse_float_finito("99.90"), 99.9)
        self.assertEqual(parse_float_finito("0.500"), 0.5)

    def test_02_analytics_manual_exits_inactive_category_sales_and_latency(self):
        from app.database import DatabaseConnection
        from app.models.order_model import Order
        from app.models.variant_model import ProductVariant
        from app.services.analytics_service import AnalyticsService

        _, vid_manual = self._criar_produto(store_id=1, sku="SKU-MAN-EXIT", stock=7, price=80.0)
        pid_inativo, vid_inativo = self._criar_produto(store_id=1, sku="SKU-INAT-CAT", stock=10, price=200.0)

        # Saída manual de 5 unidades (sobram 2 un -> 12 dias cobertura) deve entrar em ruptura e sair do Estoque Parado
        self.assertTrue(
            ProductVariant.registrar_movimento(
                variant_id=vid_manual,
                store_id=1,
                user_id=1,
                tipo="saida",
                quantidade=5,
                motivo="Saída manual balcão",
            )
        )

        # Venda de produto que depois é desativado: categoria ainda deve fechar com resumo
        Order.criar_pedido_com_baixa(
            1, "shopee", "Cliente Histórico", [{"variant_id": vid_inativo, "quantity": 2}], external_order_id="HIST-01"
        )
        with DatabaseConnection(immediate=True) as conn:
            conn.execute("UPDATE products SET is_active = 0 WHERE id = ?", (pid_inativo,))
            # Insere 1 job com latência 0 (erro local) e 1 job com latência 120ms
            conn.execute(
                """
                INSERT INTO sync_jobs (store_id, variant_id, channel, job_type, status, latency_ms, created_at, updated_at)
                VALUES (1, ?, 'shopee', 'stock_push', 'failed', 0, '2026-12-01 10:00:00', '2026-12-01 10:00:00'),
                       (1, ?, 'shopee', 'stock_push', 'success', 120, '2026-12-01 10:01:00', '2026-12-01 10:01:00')
                """,
                (vid_manual, vid_manual),
            )

        data = AnalyticsService.obter_painel_completo(1, days=30, channel="all", is_gestor=True)
        dead_skus = [d["sku"] for d in data["inventory"]["dead_stock"]]
        self.assertNotIn("SKU-MAN-EXIT", dead_skus)

        manual_item = next(x for x in data["inventory"]["rupture_risk"] if x["sku"] == "SKU-MAN-EXIT")
        self.assertGreater(manual_item["avg_daily_sales"], 0)
        self.assertIsNotNone(manual_item["coverage_days"])

        total_cat_sold = sum(c["sold_units"] for c in data["categories"])
        total_cat_rev = round(sum(c["revenue"] for c in data["categories"]), 2)
        self.assertEqual(total_cat_sold, data["summary"]["pecas_vendidas"])
        self.assertEqual(total_cat_rev, data["summary"]["receita_periodo"])
        self.assertEqual(data["sync_health"]["avg_latency_ms"], 120)

    def test_03_stock_exit_default_reason_and_unique_order_codes(self):
        from app.models.order_model import Order
        from app.models.stock_movement_model import StockMovement

        _, vid = self._criar_produto(store_id=1, sku="SKU-MOV-DEF", stock=10)
        csrf = self._login(self.client)

        resp = self.client.post(
            f"/stock/variant/{vid}/movement",
            data={"csrf_token": csrf, "movement_type": "saida", "quantity": "2", "reason": ""},
            follow_redirects=False,
        )
        self.assertEqual(resp.status_code, 302)
        movs = StockMovement.listar_por_variante(vid, 1, limite=5)
        self.assertEqual(movs[0].reason, "Saída manual")

        codigos = {Order.gerar_codigo_externo("shopee") for _ in range(200)}
        self.assertEqual(len(codigos), 200)
        self.assertTrue(all(re.fullmatch(r"SHP-\d{12}-[0-9A-F]{6}", c) for c in codigos))

    def test_04_json_error_handlers_and_404_navigation_target(self):
        # Visitante deslogado em 404 aponta para landing '/'
        r404_anon = self.client.get("/pagina-totalmente-inexistente")
        self.assertEqual(r404_anon.status_code, 404)
        self.assertIn('href="/"', r404_anon.get_data(as_text=True))

        # Rota /api/* inexistente retorna JSON 404
        r_api_404 = self.client.get("/api/nao-existe")
        self.assertEqual(r_api_404.status_code, 404)
        self.assertEqual(r_api_404.get_json()["error"], "not_found")

        # Rota webhook inexistente retorna JSON (404 em GET, 403 em POST sem CSRF)
        r_wh_404 = self.client.get("/orders/webhook/extra/inexistente")
        self.assertEqual(r_wh_404.status_code, 404)
        self.assertEqual(r_wh_404.get_json()["error"], "not_found")

        # Autenticado: 404 HTML aponta para /welcome e 403 JSON retorna JSON
        self._login(self.client)
        r404_auth = self.client.get("/pagina-totalmente-inexistente")
        self.assertEqual(r404_auth.status_code, 404)
        self.assertIn('href="/welcome"', r404_auth.get_data(as_text=True))

        r403_json = self.client.post(
            "/integrations/channel/amazon/test",
            headers={"Accept": "application/json"},
        )
        self.assertEqual(r403_json.status_code, 403)
        self.assertEqual(r403_json.get_json()["error"], "forbidden")

    def test_05_upload_extension_magic_bytes_match_and_vault_master_key(self):
        from app.utils.upload import salvar_imagem_produto, remover_imagem_produto
        from app.utils.crypto import encrypt_secret, decrypt_secret, VaultDecryptionError

        png_bytes = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
        with self.app.app_context():
            # Bytes PNG com extensão .jpg deve ser recusado
            fake_jpg = FileStorage(stream=io.BytesIO(png_bytes), filename="spoofed.jpg", content_type="image/jpeg")
            with self.assertRaises(ValueError):
                salvar_imagem_produto(fake_jpg)

            # Bytes PNG com extensão .png deve ser aceito e limpo após o teste
            real_png = FileStorage(stream=io.BytesIO(png_bytes), filename="valido.png", content_type="image/png")
            saved_rel = salvar_imagem_produto(real_png, prefixo="test_med")
            self.assertIsNotNone(saved_rel)
            remover_imagem_produto(saved_rel)

        # VAULT_MASTER_KEY isolada da SECRET_KEY
        self.app.config["VAULT_MASTER_KEY"] = "chave-cofre-dedicada-teste-123"
        with self.app.app_context():
            enc = encrypt_secret("tok-isolado-999")
            self.assertEqual(decrypt_secret(enc), "tok-isolado-999")
            self.app.config["VAULT_MASTER_KEY"] = "outra-chave-cofre-errada"
            with self.assertRaises(VaultDecryptionError):
                decrypt_secret(enc)
        self.app.config["VAULT_MASTER_KEY"] = None

    def test_06_password_max_len_and_store_validation_preserves_form(self):
        csrf_reg = self._get_csrf(self.client, "/auth/cadastro")
        huge_pwd = "A" * 135
        r_huge = self.client.post(
            "/auth/cadastro",
            data={
                "csrf_token": csrf_reg,
                "store_name": "Loja Teste",
                "name": "Tester",
                "email": "hugepwd@loja.com",
                "password": huge_pwd,
                "confirm_password": huge_pwd,
            },
        )
        self.assertEqual(r_huge.status_code, 200)
        self.assertIn("128", r_huge.get_data(as_text=True))

        csrf = self._login(self.client)
        r_bad_doc = self.client.post(
            "/store/settings",
            data={
                "csrf_token": csrf,
                "name": "Loja Preservada",
                "document": "123.45",
                "phone": "(11) 99999-8888",
            },
        )
        html_doc = r_bad_doc.get_data(as_text=True)
        self.assertIn("CPF (11 dígitos) ou CNPJ (14 dígitos)", html_doc)
        self.assertIn("Loja Preservada", html_doc)
        self.assertIn("123.45", html_doc)

    def test_07_landing_zero_404_attrs_sri_and_empty_catalog_ux(self):
        landing_html = self.client.get("/landing").get_data(as_text=True)
        self.assertNotIn("data-rive-src=", landing_html)
        self.assertNotIn("data-video-src=", landing_html)
        self.assertGreaterEqual(landing_html.count('integrity="sha384-'), 5)

        self._login(self.client)
        # Loja vazia (0 produtos): sem botão morto em /orders/ e com orientação em /integrations/*
        orders_html = self.client.get("/orders/").get_data(as_text=True)
        self.assertNotIn('id="btn-random-customer"', orders_html)

        mappings_html = self.client.get("/integrations/mappings").get_data(as_text=True)
        self.assertIn("Cadastrar Primeiro Produto", mappings_html)

        logs_html = self.client.get("/integrations/logs").get_data(as_text=True)
        self.assertIn("Cadastrar Primeiro Produto", logs_html)
        self.assertIn('name="channel"', logs_html)

    def test_08_mappings_price_column_pagination_and_concurrent_race(self):
        from app.models.channel_connection_model import ChannelConnection
        from app.models.channel_listing_model import ChannelListing
        from app.models.variant_model import ProductVariant

        ChannelConnection.salvar_configuracao(1, "shopee", status="connected", mode="sandbox", seller_external_id="SHP-PAG-01")
        ChannelConnection.salvar_configuracao(1, "mercadolivre", status="connected", mode="sandbox", seller_external_id="ML-PAG-01")

        # Cria 28 variantes vinculadas para validar paginação (25 por página) e coluna Preço Canal
        last_vid = None
        for idx in range(28):
            _, vid = self._criar_produto(store_id=1, sku=f"SKU-PG-{idx:02d}", stock=3, price=100.0)
            ChannelListing.vincular_ou_atualizar(
                1,
                vid,
                "shopee",
                f"SHP-PG-{idx:02d}",
                price_override=149.90 if idx == 0 else None,
            )
            last_vid = vid

        csrf = self._login(self.client)
        p1_html = self.client.get("/integrations/mappings?page=1").get_data(as_text=True)
        self.assertIn("Preço Canal", p1_html)
        self.assertIn("Específico", p1_html)
        self.assertIn("page=2", p1_html)

        p2_html = self.client.get("/integrations/mappings?page=2").get_data(as_text=True)
        self.assertIn("Mostrando página <strong>2</strong> de <strong>2</strong>", p2_html)

        # Corrida real concorrente com ThreadPoolExecutor + Barrier
        r_race = self.client.post(
            "/integrations/simulate-race",
            data={
                "csrf_token": csrf,
                "variant_id": str(last_vid),
                "channel_a": "shopee",
                "channel_b": "mercadolivre",
            },
            follow_redirects=True,
        )
        race_html = r_race.get_data(as_text=True)
        self.assertIn("confirmou #", race_html)
        self.assertIn("0 overselling", race_html)
        self.assertEqual(ProductVariant.buscar_por_id(last_vid, 1).stock_quantity, 0)

    def test_09_utc_timestamps_display_timezone_and_bootstrap_password(self):
        from datetime import timezone
        from app import format_datetime
        from app.models.user_model import User
        from app.utils.helpers import utc_now, utc_now_str

        # Senha inicial de bootstrap tem >= 6 caracteres ('admin123') e recusa a antiga ('admin')
        admin = User.buscar_por_email("admin@shopee.com")
        self.assertIsNotNone(admin)
        self.assertTrue(admin.check_password("admin123"))
        self.assertFalse(admin.check_password("admin"))

        # Helpers UTC são timezone-aware e produzem formato canônico
        now_dt = utc_now()
        self.assertEqual(now_dt.tzinfo, timezone.utc)
        self.assertRegex(utc_now_str(), r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$")

        # format_datetime converte UTC armazenado para fuso de exibição (padrão UTC-3)
        prev_tz = Config.DISPLAY_TIMEZONE_OFFSET_HOURS
        try:
            Config.DISPLAY_TIMEZONE_OFFSET_HOURS = -3
            self.assertEqual(format_datetime("2026-12-04 18:30:00"), "04/12/2026 15:30:00")
            self.assertEqual(format_datetime("2026-12-04 01:15:00"), "03/12/2026 22:15:00")
        finally:
            Config.DISPLAY_TIMEZONE_OFFSET_HOURS = prev_tz


if __name__ == "__main__":
    unittest.main()
