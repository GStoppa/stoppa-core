import os
import re
import tempfile
import unittest
from werkzeug.security import generate_password_hash

from config import Config


class MultichannelIntegrationTestSuite(unittest.TestCase):
    def setUp(self):
        fd, self.temp_db = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        self._prev_db = Config.DATABASE
        self._prev_auto = Config.SYNC_AUTO_DISPATCH
        Config.DATABASE = self.temp_db
        Config.SYNC_AUTO_DISPATCH = True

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

    def _criar_produto_teste(self, store_id: int = 1, sku: str = "SKU-CORE-01", stock: int = 10, price: float = 120.0) -> int:
        from app.database import DatabaseConnection
        with DatabaseConnection(immediate=True) as conn:
            c = conn.cursor()
            c.execute(
                "INSERT INTO products (store_id, name, is_active, created_at) VALUES (?, 'Produto Hub', 1, '2026-11-29 15:00:00')",
                (store_id,),
            )
            pid = c.lastrowid
            c.execute(
                """
                INSERT INTO product_variants (product_id, sku, variant_name, price, stock_quantity, min_stock, created_at)
                VALUES (?, ?, 'Padrão', ?, ?, 2, '2026-11-29 15:00:00')
                """,
                (pid, sku, price, stock),
            )
            return c.lastrowid

    def _login(self, email: str, password: str):
        page = self.client.get("/auth/login").get_data(as_text=True)
        m = re.search(r'name="csrf_token"[^>]*value="([^"]+)"', page)
        self.assertIsNotNone(m)
        csrf = m.group(1)
        resp = self.client.post(
            "/auth/login",
            data={"csrf_token": csrf, "email": email, "password": password},
            follow_redirects=True,
        )
        self.assertEqual(resp.status_code, 200)
        return csrf

    def test_01_crypto_aead_and_tamper_detection(self):
        from app.utils.crypto import encrypt_secret, decrypt_secret, mask_secret, VaultDecryptionError

        raw = "shpat_live_token_abcdef9876"
        enc1 = encrypt_secret(raw, secret_key="chave-teste-1")
        enc2 = encrypt_secret(raw, secret_key="chave-teste-1")
        self.assertTrue(enc1.startswith("enc:v1:"))
        self.assertNotEqual(enc1, enc2)  # nonce aleatório por cifra
        self.assertEqual(decrypt_secret(enc1, secret_key="chave-teste-1"), raw)
        self.assertTrue(mask_secret(raw).endswith("9876"))

        # Chave incorreta deve falhar na verificação HMAC antes de decifrar
        with self.assertRaises(VaultDecryptionError):
            decrypt_secret(enc1, secret_key="chave-errada")

        # Adulteração de 1 caractere no payload cifrado deve falhar
        ultimo = "A" if enc1[-1] != "A" else "B"
        adulterado = enc1[:-1] + ultimo
        with self.assertRaises(VaultDecryptionError):
            decrypt_secret(adulterado, secret_key="chave-teste-1")

    def test_02_multitenant_isolation_and_alphabetical_channels(self):
        from app.models.store_model import Store
        from app.models.channel_connection_model import ChannelConnection
        from app.models.channel_listing_model import ChannelListing

        conns_loja1 = ChannelConnection.listar_por_loja(1)
        self.assertEqual(
            [c.channel for c in conns_loja1],
            ["aliexpress", "amazon", "mercadolivre", "shein", "shopee", "tiktok"],
        )

        loja2 = Store(name="Loja Isolada 2").salvar()
        vid1 = self._criar_produto_teste(store_id=1, sku="SKU-L1")
        vid2 = self._criar_produto_teste(store_id=loja2.id, sku="SKU-L2")

        ChannelListing.vincular_ou_atualizar(1, vid1, "amazon", "ASIN-L1")
        ChannelListing.vincular_ou_atualizar(loja2.id, vid2, "amazon", "ASIN-L2")

        # Loja 1 não pode ver nem remover vínculo da Loja 2
        lista_l1 = ChannelListing.listar_por_loja(1)
        self.assertEqual(len(lista_l1), 1)
        self.assertEqual(lista_l1[0].external_item_id, "ASIN-L1")

        lista_l2 = ChannelListing.listar_por_loja(loja2.id)
        self.assertFalse(ChannelListing.desvincular(lista_l2[0].id, store_id=1))

    def test_03_job_coalescence_and_stock_buffer(self):
        from app.models.channel_connection_model import ChannelConnection
        from app.models.channel_listing_model import ChannelListing
        from app.models.variant_model import ProductVariant
        from app.models.sync_job_model import SyncJob
        from app.services.sync_engine import SyncEngine

        for ch in ("aliexpress", "amazon"):
            ChannelConnection.salvar_configuracao(store_id=1, channel=ch, status="connected", mode="sandbox")

        vid = self._criar_produto_teste(store_id=1, sku="SKU-COAL", stock=20)
        l_ali = ChannelListing.vincular_ou_atualizar(1, vid, "aliexpress", "ALI-01", stock_buffer=0)
        l_amz = ChannelListing.vincular_ou_atualizar(1, vid, "amazon", "ASIN-01", stock_buffer=3)

        Config.SYNC_AUTO_DISPATCH = False
        for novo_saldo in (18, 15, 12, 9, 7):
            ProductVariant.atualizar_stock(vid, 1, novo_saldo, user_id=1, motivo="Ajuste rápido")

        prontos = SyncJob.buscar_prontos(1)
        self.assertEqual(len(prontos), 2)
        mapa = {j.channel: j for j in prontos}
        self.assertEqual(mapa["aliexpress"].target_stock, 7)
        self.assertEqual(mapa["aliexpress"].coalesced_count, 4)
        self.assertEqual(mapa["amazon"].target_stock, 4)  # 7 - buffer(3)
        self.assertEqual(mapa["amazon"].coalesced_count, 4)

        res = SyncEngine.processar_fila(1)
        self.assertEqual(res["succeeded"], 2)
        self.assertEqual(ChannelListing.buscar_por_id(l_ali.id, 1).remote_stock_snapshot, 7)
        self.assertEqual(ChannelListing.buscar_por_id(l_amz.id, 1).remote_stock_snapshot, 4)

    def test_04_webhook_idempotency_native_payload_and_cancel_restock(self):
        from app.models.store_model import Store
        from app.models.channel_connection_model import ChannelConnection
        from app.models.channel_listing_model import ChannelListing
        from app.models.order_model import Order

        for ch in ("shopee", "mercadolivre", "tiktok"):
            ChannelConnection.salvar_configuracao(
                store_id=1,
                channel=ch,
                status="connected",
                mode="sandbox",
                seller_external_id=f"{ch.upper()}-SELLER-1",
            )

        vid = self._criar_produto_teste(store_id=1, sku="SKU-INTERNO-99", stock=6, price=80.0)
        ChannelListing.vincular_ou_atualizar(1, vid, "shopee", "SHP-ITEM-9", external_sku="SHP-EXT-SKU")
        l_mlb = ChannelListing.vincular_ou_atualizar(1, vid, "mercadolivre", "MLB-ITEM-9")
        l_tts = ChannelListing.vincular_ou_atualizar(1, vid, "tiktok", "TTS-ITEM-9")

        store = Store.buscar_por_id(1)
        native_shopee_payload = {
            "shop_id": "SHOPEE-SELLER-1",
            "order_sn": "SHP-NATIVE-2026",
            "customer_name": "Maria Compradora",
            "item_list": [
                {"model_sku": "SHP-EXT-SKU", "model_quantity_purchased": 2, "model_discounted_price": 79.90}
            ],
        }

        r1 = self.client.post(
            "/orders/webhook/shopee",
            json=native_shopee_payload,
            headers={"X-Webhook-Secret": store.webhook_secret},
        )
        self.assertEqual(r1.status_code, 201)
        self.assertFalse(r1.get_json()["idempotent"])

        # Reenvio idempotente não pode abater estoque novamente
        r2 = self.client.post(
            "/orders/webhook/shopee",
            json=native_shopee_payload,
            headers={"X-Webhook-Secret": store.webhook_secret},
        )
        self.assertEqual(r2.status_code, 200)
        self.assertTrue(r2.get_json()["idempotent"])

        # Mercado Livre e TikTok Shop devem estar sincronizados automaticamente com 4 un
        self.assertEqual(ChannelListing.buscar_por_id(l_mlb.id, 1).remote_stock_snapshot, 4)
        self.assertEqual(ChannelListing.buscar_por_id(l_tts.id, 1).remote_stock_snapshot, 4)

        # Cancelar pedido deve estornar +2 un e propagar 6 un para todos os canais
        order_id = r1.get_json()["order"]["id"]
        ok, _ = Order.atualizar_status(order_id, 1, "cancelado", user_id=1)
        self.assertTrue(ok)
        self.assertEqual(ChannelListing.buscar_por_id(l_mlb.id, 1).remote_stock_snapshot, 6)
        self.assertEqual(ChannelListing.buscar_por_id(l_tts.id, 1).remote_stock_snapshot, 6)

    def test_05_last_item_race_and_zero_propagation(self):
        from app.models.channel_connection_model import ChannelConnection
        from app.models.channel_listing_model import ChannelListing
        from app.models.order_model import Order, InsufficientStockError

        for ch in ("shopee", "mercadolivre", "amazon"):
            ChannelConnection.salvar_configuracao(store_id=1, channel=ch, status="connected", mode="sandbox")

        vid = self._criar_produto_teste(store_id=1, sku="ULTIMA-PECA-01", stock=1)
        ChannelListing.vincular_ou_atualizar(1, vid, "shopee", "SHP-LAST")
        ChannelListing.vincular_ou_atualizar(1, vid, "mercadolivre", "MLB-LAST")
        l_amz = ChannelListing.vincular_ou_atualizar(1, vid, "amazon", "AMZ-LAST")

        pedido_ok, criado = Order.criar_pedido_com_baixa(
            store_id=1,
            channel="shopee",
            customer_name="Cliente 1",
            items_input=[{"variant_id": vid, "quantity": 1}],
            external_order_id="RACE-1",
        )
        self.assertTrue(criado)
        self.assertIsNotNone(pedido_ok)

        with self.assertRaises(InsufficientStockError):
            Order.criar_pedido_com_baixa(
                store_id=1,
                channel="mercadolivre",
                customer_name="Cliente 2",
                items_input=[{"variant_id": vid, "quantity": 1}],
                external_order_id="RACE-2",
            )

        self.assertEqual(ChannelListing.buscar_por_id(l_amz.id, 1).remote_stock_snapshot, 0)

    def test_06_exponential_backoff_dead_letter_and_retry(self):
        from app.models.channel_connection_model import ChannelConnection
        from app.models.channel_listing_model import ChannelListing
        from app.models.sync_job_model import SyncJob
        from app.services.sync_engine import SyncEngine

        ChannelConnection.salvar_configuracao(
            store_id=1, channel="shein", status="connected", mode="sandbox", sandbox_fail_rate=1.0
        )
        vid = self._criar_produto_teste(store_id=1, sku="SKU-RETRY", stock=5)
        listing = ChannelListing.vincular_ou_atualizar(1, vid, "shein", "SHN-RETRY")

        job_id, _ = SyncJob.enfileirar_ou_coalescer(1, vid, "shein", listing_id=listing.id, target_stock=5, max_attempts=2)
        r1 = SyncEngine.processar_fila(1, ignorar_backoff=True)
        self.assertEqual(r1["failed"], 1)

        r2 = SyncEngine.processar_fila(1, ignorar_backoff=True)
        self.assertEqual(r2["dead_letter"], 1)

        # Corrige taxa de falha e reativa o job dead-letter
        ChannelConnection.salvar_configuracao(
            store_id=1, channel="shein", status="connected", mode="sandbox", sandbox_fail_rate=0.0
        )
        self.assertTrue(SyncJob.reativar_para_fila(job_id, 1))
        r3 = SyncEngine.processar_fila(1, ignorar_backoff=True)
        self.assertEqual(r3["succeeded"], 1)

    def test_07_drift_reconciliation_and_one_click_fix(self):
        from app.models.channel_connection_model import ChannelConnection
        from app.models.channel_listing_model import ChannelListing
        from app.services.sync_engine import SyncEngine

        ChannelConnection.salvar_configuracao(store_id=1, channel="tiktok", status="connected", mode="sandbox")
        vid = self._criar_produto_teste(store_id=1, sku="SKU-DRIFT", stock=12)
        listing = ChannelListing.vincular_ou_atualizar(1, vid, "tiktok", "TTS-DRIFT", stock_buffer=2)

        # Esperado efetivo = 10; simula alteração externa para 25
        ChannelListing.simular_divergencia_remota(listing.id, 1, 25)
        rel = SyncEngine.reconciliar_divergencias(1)
        self.assertEqual(rel["drifts_found"], 1)
        self.assertEqual(ChannelListing.buscar_por_id(listing.id, 1).drift_detected, 1)

        fix = SyncEngine.corrigir_divergencias(1, listing_id=listing.id)
        self.assertEqual(fix["succeeded"], 1)
        atualizado = ChannelListing.buscar_por_id(listing.id, 1)
        self.assertEqual(atualizado.drift_detected, 0)
        self.assertEqual(atualizado.remote_stock_snapshot, 10)

    def test_08_integrations_panel_rbac_csrf_and_routes(self):
        from app.database import DatabaseConnection

        # Cria usuário operator para validar bloqueio RBAC 403
        with DatabaseConnection(immediate=True) as conn:
            conn.cursor().execute(
                """
                INSERT INTO users (store_id, name, email, password_hash, role, created_at)
                VALUES (1, 'Operador', 'op@shopee.com', ?, 'operator', '2026-11-29 15:00:00')
                """,
                (generate_password_hash("senha123"),),
            )

        self._login("op@shopee.com", "senha123")
        self.assertEqual(self.client.get("/integrations/").status_code, 403)

        # Novo test_client limpo para autenticar como owner padrão
        owner_client = self.app.test_client()
        login_html = owner_client.get("/auth/login").get_data(as_text=True)
        m_login = re.search(r'name="csrf_token"[^>]*value="([^"]+)"', login_html)
        self.assertIsNotNone(m_login)
        owner_client.post(
            "/auth/login",
            data={"csrf_token": m_login.group(1), "email": "admin@shopee.com", "password": "admin123"},
            follow_redirects=True,
        )

        for path in ("/integrations/", "/integrations/mappings", "/integrations/logs"):
            r = owner_client.get(path)
            self.assertEqual(r.status_code, 200, f"Falha em GET {path}")

        # Extrai CSRF da página /integrations/
        html = owner_client.get("/integrations/").get_data(as_text=True)
        m = re.search(r'data-csrf="([^"]+)"', html)
        self.assertIsNotNone(m)
        csrf = m.group(1)

        # Sem CSRF deve retornar 403
        r_no_csrf = owner_client.post("/integrations/channel/amazon/test")
        self.assertEqual(r_no_csrf.status_code, 403)

        # Com CSRF via fetch JSON deve retornar 200
        r_ajax = owner_client.post(
            "/integrations/channel/amazon/test",
            headers={"Accept": "application/json", "X-CSRF-Token": csrf},
        )
        self.assertEqual(r_ajax.status_code, 200)
        self.assertTrue(r_ajax.get_json()["ok"])

        # Testa salvamento de canal, mapeamento de SKU, reconciliação e corrida via HTTP POST
        vid = self._criar_produto_teste(store_id=1, sku="SKU-PANEL-RACE", stock=1)
        r_save_ch = owner_client.post(
            "/integrations/channel/amazon/save",
            data={
                "csrf_token": csrf,
                "mode": "sandbox",
                "connect_status": "connected",
                "seller_external_id": "AMZ-UI-01",
                "access_token": "tok_ui_1234",
                "auto_sync_stock": "1",
                "sandbox_fail_rate_pct": "0",
                "sandbox_latency_ms": "30",
            },
            follow_redirects=True,
        )
        self.assertEqual(r_save_ch.status_code, 200)

        r_save_map = owner_client.post(
            "/integrations/mappings/save",
            data={
                "csrf_token": csrf,
                "variant_id": str(vid),
                "channel": "amazon",
                "external_item_id": "ASIN-UI-RACE",
                "stock_buffer": "0",
            },
            follow_redirects=True,
        )
        self.assertEqual(r_save_map.status_code, 200)
        self.assertIn("ASIN-UI-RACE", r_save_map.get_data(as_text=True))

        r_race = owner_client.post(
            "/integrations/simulate-race",
            data={
                "csrf_token": csrf,
                "variant_id": str(vid),
                "channel_a": "shopee",
                "channel_b": "mercadolivre",
            },
            follow_redirects=True,
        )
        self.assertEqual(r_race.status_code, 200)
        self.assertIn("0 overselling", r_race.get_data(as_text=True))


if __name__ == "__main__":
    unittest.main()
