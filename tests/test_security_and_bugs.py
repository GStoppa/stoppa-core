import os
import re
import tempfile
import unittest

from config import Config


class SecurityAndCriticalBugsTestSuite(unittest.TestCase):
    def setUp(self):
        fd, self.temp_db = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        self._prev_db = Config.DATABASE
        self._prev_auto = Config.SYNC_AUTO_DISPATCH
        Config.DATABASE = self.temp_db
        Config.SYNC_AUTO_DISPATCH = True

        # Limpa buckets do rate limiter entre testes para isolamento determinístico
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

    def _criar_produto_teste(
        self,
        store_id: int = 1,
        sku: str = "SKU-SEC-01",
        stock: int = 10,
        price: float = 120.0,
    ) -> tuple[int, int]:
        from app.database import DatabaseConnection

        with DatabaseConnection(immediate=True) as conn:
            c = conn.cursor()
            c.execute(
                "INSERT INTO products (store_id, name, is_active, created_at) VALUES (?, 'Produto Auditoria', 1, '2026-11-29 15:00:00')",
                (store_id,),
            )
            pid = c.lastrowid
            c.execute(
                """
                INSERT INTO product_variants (product_id, sku, variant_name, price, cost_price, stock_quantity, min_stock, created_at)
                VALUES (?, ?, 'Padrão', ?, 50.0, ?, 2, '2026-11-29 15:00:00')
                """,
                (pid, sku, price, stock),
            )
            vid = c.lastrowid
            return pid, vid

    def _get_csrf(self, client, path: str = "/auth/login") -> str:
        resp = client.get(path)
        self.assertEqual(resp.status_code, 200, f"Esperado HTTP 200 em {path}, recebido {resp.status_code}")
        html = resp.get_data(as_text=True)
        m = re.search(r'name="csrf_token"[^>]*value="([^"]+)"', html)
        if not m:
            m = re.search(r'data-csrf="([^"]+)"', html)
        self.assertIsNotNone(m, f"CSRF token não encontrado em {path}")
        return m.group(1)

    def _login(self, client, email: str, password: str) -> str:
        csrf = self._get_csrf(client, "/auth/login")
        resp = client.post(
            "/auth/login",
            data={"csrf_token": csrf, "email": email, "password": password},
            follow_redirects=True,
        )
        self.assertEqual(resp.status_code, 200)
        return self._get_csrf(client, "/welcome")

    # ------------------------------------------------------------------
    # 1. Dashboard Restock URL + Endpoint funcional
    # ------------------------------------------------------------------
    def test_01_dashboard_restock_endpoint_and_url_template(self):
        from app.models.variant_model import ProductVariant

        _, vid = self._criar_produto_teste(store_id=1, sku="SKU-RST-01", stock=3)
        csrf = self._login(self.client, "admin@shopee.com", "admin123")

        html = self.client.get("/welcome").get_data(as_text=True)
        m = re.search(r'data-stock-url-tpl="([^"]+)"', html)
        self.assertIsNotNone(m)
        tpl = m.group(1)
        self.assertEqual(tpl, "/stock/variant/0/stock")

        # Replica exatamente a substituição corrigida de dashboard.js
        resolved = re.sub(r"/0(/|$)", f"/{vid}\\1", tpl, count=1)
        self.assertEqual(resolved, f"/stock/variant/{vid}/stock")

        resp = self.client.post(
            resolved,
            data={
                "csrf_token": csrf,
                "stock_quantity": "15",
                "expected_stock": "3",
                "reason": "Reposição Dashboard",
            },
            follow_redirects=False,
        )
        self.assertEqual(resp.status_code, 302)
        v = ProductVariant.buscar_por_id(vid, 1)
        self.assertEqual(v.stock_quantity, 15)

    # ------------------------------------------------------------------
    # 2. edit_product propaga estoque, preço e is_active=0 (sem drift falso)
    # ------------------------------------------------------------------
    def test_02_edit_product_propagates_stock_price_and_inactive_zero(self):
        from app.models.channel_connection_model import ChannelConnection
        from app.models.channel_listing_model import ChannelListing
        from app.models.product_model import Product
        from app.models.sync_job_model import SyncJob
        from app.services.sync_engine import SyncEngine

        pid, vid = self._criar_produto_teste(store_id=1, sku="SKU-EDIT-SYNC", stock=10, price=120.0)
        ChannelConnection.salvar_configuracao(
            1, "shopee", status="connected", mode="sandbox", seller_external_id="SHP-EDIT-01"
        )
        listing = ChannelListing.vincular_ou_atualizar(1, vid, "shopee", "SHP-ITEM-EDIT-01")
        csrf = self._login(self.client, "admin@shopee.com", "admin123")

        # Edição: altera preço (120 -> 159,90) e estoque (10 -> 18) mantendo ativo
        resp = self.client.post(
            f"/products/{pid}/editar",
            data={
                "csrf_token": csrf,
                "name": "Produto Auditoria Atualizado",
                "is_active": "1",
                f"v_name_{vid}": "Padrão",
                f"v_sku_{vid}": "SKU-EDIT-SYNC",
                f"v_cost_{vid}": "50,00",
                f"v_price_{vid}": "159,90",
                f"v_min_{vid}": "2",
                f"v_stock_{vid}": "18",
                f"v_stock_orig_{vid}": "10",
            },
            follow_redirects=False,
        )
        self.assertEqual(resp.status_code, 302)

        jobs = SyncJob.listar_por_loja(1, limite=20)
        job_types = {j.job_type for j in jobs}
        self.assertIn("stock_push", job_types)
        self.assertIn("price_push", job_types)
        self.assertTrue(all(j.status == "success" for j in jobs))

        listing_after = ChannelListing.buscar_por_id(listing.id, 1)
        self.assertEqual(listing_after.last_pushed_stock, 18)

        # Pausa produto (is_active inválido -> normalizado para 0 sem erro CHECK)
        resp2 = self.client.post(
            f"/products/{pid}/editar",
            data={
                "csrf_token": csrf,
                "name": "Produto Auditoria Pausado",
                "is_active": "valor-invalido",
                f"v_name_{vid}": "Padrão",
                f"v_sku_{vid}": "SKU-EDIT-SYNC",
                f"v_cost_{vid}": "50,00",
                f"v_price_{vid}": "159,90",
                f"v_min_{vid}": "2",
                f"v_stock_{vid}": "18",
                f"v_stock_orig_{vid}": "18",
            },
            follow_redirects=False,
        )
        self.assertEqual(resp2.status_code, 302)

        prod = Product.buscar_por_id(pid, 1)
        self.assertEqual(prod.is_active, 0)

        listing_paused = ChannelListing.buscar_por_id(listing.id, 1)
        self.assertEqual(listing_paused.effective_stock, 0)
        self.assertEqual(listing_paused.last_pushed_stock, 0)

        # Reconciliação em produto inativo NÃO deve republicar estoque 18
        rec = SyncEngine.reconciliar_divergencias(1)
        self.assertEqual(rec["drifts_found"], 0)
        listing_rec = ChannelListing.buscar_por_id(listing.id, 1)
        self.assertEqual(listing_rec.last_pushed_stock, 0)

    # ------------------------------------------------------------------
    # 3. Trava atômica 'processing' no SyncJob evita Lost Update
    # ------------------------------------------------------------------
    def test_03_sync_job_processing_lock_prevents_lost_update(self):
        from app.models.channel_connection_model import ChannelConnection
        from app.models.channel_listing_model import ChannelListing
        from app.models.sync_job_model import SyncJob

        Config.SYNC_AUTO_DISPATCH = False
        _, vid = self._criar_produto_teste(store_id=1, sku="SKU-LOCK-01", stock=10)
        ChannelConnection.salvar_configuracao(
            1, "amazon", status="connected", mode="sandbox", seller_external_id="AMZ-LOCK-01"
        )
        listing = ChannelListing.vincular_ou_atualizar(1, vid, "amazon", "ASIN-LOCK-01")

        job1_id, coal1 = SyncJob.enfileirar_ou_coalescer(
            store_id=1,
            listing_id=listing.id,
            variant_id=vid,
            channel="amazon",
            target_stock=10,
            trigger_source="manual",
        )
        self.assertFalse(coal1)
        reservados = SyncJob.reservar_lote_para_processamento(1, limite=10)
        self.assertEqual(len(reservados), 1)
        self.assertEqual(reservados[0].id, job1_id)
        self.assertEqual(reservados[0].status, "processing")

        # Nova venda chega enquanto job1 está em voo ('processing')
        job2_id, coal2 = SyncJob.enfileirar_ou_coalescer(
            store_id=1,
            listing_id=listing.id,
            variant_id=vid,
            channel="amazon",
            target_stock=4,
            trigger_source="order_sale",
        )
        self.assertFalse(coal2)
        self.assertNotEqual(job1_id, job2_id)

        # Concluir job1 NÃO pode apagar ou sobrescrever job2
        SyncJob.marcar_sucesso(job1_id, 1)
        proximos = SyncJob.reservar_lote_para_processamento(1, limite=10)
        self.assertEqual(len(proximos), 1)
        self.assertEqual(proximos[0].id, job2_id)
        self.assertEqual(proximos[0].target_stock, 4)

    # ------------------------------------------------------------------
    # 4. auto_vincular_por_sku honesto + unicidade de external_item_id
    # ------------------------------------------------------------------
    def test_04_auto_vincular_honest_sync_and_duplicate_external_id(self):
        from app.models.channel_connection_model import ChannelConnection
        from app.models.channel_listing_model import ChannelListing

        _, vid1 = self._criar_produto_teste(store_id=1, sku="SKU-AUTO-01", stock=7)
        _, vid2 = self._criar_produto_teste(store_id=1, sku="SKU-AUTO-02", stock=5)

        # Canal live SEM credenciais: auto-vínculo deve falhar honestamente no push
        ChannelConnection.salvar_configuracao(
            1, "amazon", status="connected", mode="live", seller_external_id="AMZ-LIVE-NOCRED"
        )
        criados = ChannelListing.auto_vincular_por_sku(1, channels=["amazon"])
        self.assertGreaterEqual(criados, 2)

        listings = [l for l in ChannelListing.listar_por_loja(1, channel="amazon") if l.variant_id == vid1]
        self.assertEqual(len(listings), 1)
        self.assertNotEqual(listings[0].sync_status, "synced")
        self.assertIsNone(listings[0].last_pushed_stock)
        self.assertIsNone(listings[0].remote_stock_snapshot)

        # Unicidade de (store_id, channel, external_item_id, external_variation_id) entre variantes distintas
        ChannelListing.vincular_ou_atualizar(1, vid1, "shopee", "SHP-DUP-999")
        with self.assertRaises(ValueError):
            ChannelListing.vincular_ou_atualizar(1, vid2, "shopee", "SHP-DUP-999")

    # ------------------------------------------------------------------
    # 5. Parser nativo Amazon SP-API (ItemPrice dict + ASIN fallback)
    # ------------------------------------------------------------------
    def test_05_native_amazon_item_price_dict_and_external_item_id(self):
        from app.integrations.channels import AmazonConnector

        payload = {
            "AmazonOrderId": "701-1234567-8901234",
            "BuyerInfo": {"BuyerName": "Cliente SP-API"},
            "OrderItems": [
                {
                    "SellerSKU": "SKU-AMZ-DICT",
                    "ASIN": "B09XYZ1234",
                    "QuantityOrdered": 2,
                    "ItemPrice": {"CurrencyCode": "BRL", "Amount": "249.90"},
                }
            ],
        }
        parsed = AmazonConnector(None).parse_webhook({}, payload)
        self.assertEqual(parsed["external_order_id"], "701-1234567-8901234")
        self.assertEqual(len(parsed["items"]), 1)
        self.assertEqual(parsed["items"][0]["sku"], "SKU-AMZ-DICT")
        self.assertEqual(parsed["items"][0]["external_item_id"], "B09XYZ1234")
        self.assertEqual(parsed["items"][0]["quantity"], 2)
        self.assertAlmostEqual(parsed["items"][0]["unit_price"], 249.90, places=2)

    # ------------------------------------------------------------------
    # 6. Sync bidirecional Store <-> ChannelConnection, unicidade multi-tenant e canal desconectado 403
    # ------------------------------------------------------------------
    def test_06_bidirectional_store_channel_sync_uniqueness_and_disconnected_webhook(self):
        from app.models.store_model import Store
        from app.models.channel_connection_model import ChannelConnection

        csrf = self._login(self.client, "admin@shopee.com", "admin123")

        # Salvar Seller ID em /store/settings deve sincronizar channel_connections
        resp = self.client.post(
            "/store/settings",
            data={
                "csrf_token": csrf,
                "name": "Loja Matriz Sync",
                "shopee_shop_id": "SHP-BIDIR-88",
            },
            follow_redirects=False,
        )
        self.assertEqual(resp.status_code, 302)

        conn_shp = ChannelConnection.buscar_por_canal(1, "shopee")
        self.assertEqual(conn_shp.seller_external_id, "SHP-BIDIR-88")
        self.assertEqual(conn_shp.status, "connected")

        # Loja 2 NÃO pode registrar o mesmo Seller ID (case-insensitive) em channel_connections
        loja2 = Store(name="Loja Concorrente").salvar()
        with self.assertRaises(ValueError):
            ChannelConnection.salvar_configuracao(
                loja2.id,
                "shopee",
                status="connected",
                mode="sandbox",
                seller_external_id="shp-bidir-88",
            )

        # Desconectar canal na Loja 1 deve refletir em /store/settings e bloquear webhook (403)
        ChannelConnection.salvar_configuracao(
            1, "shopee", status="disconnected", mode="sandbox", seller_external_id="SHP-BIDIR-88"
        )
        settings_html = self.client.get("/store/settings").get_data(as_text=True)
        self.assertIn("Desconectado", settings_html)

        store1 = Store.buscar_por_id(1)
        wh_resp = self.client.post(
            "/orders/webhook/shopee",
            headers={"X-Webhook-Secret": store1.webhook_secret},
            json={
                "shop_id": "SHP-BIDIR-88",
                "external_order_id": "PED-DISCONN-01",
                "items": [{"sku": "SKU-ANY", "quantity": 1}],
            },
        )
        self.assertEqual(wh_resp.status_code, 403)
        self.assertEqual(wh_resp.get_json()["error"], "channel_disconnected")

    # ------------------------------------------------------------------
    # 7. Segurança de Webhooks: sem oracle 404 vs 401, fail-closed e canal inválido antes do rate limit
    # ------------------------------------------------------------------
    def test_07_webhook_security_no_oracle_fail_closed_and_channel_first(self):
        from app.models.order_model import Order, OrderAuthError
        from app.models.channel_connection_model import ChannelConnection

        ChannelConnection.salvar_configuracao(
            1, "shopee", status="connected", mode="sandbox", seller_external_id="SHP-ORACLE-01"
        )

        # Fail-closed se provided_secret for omitido na chamada interna
        with self.assertRaises(OrderAuthError):
            Order.resolver_loja_webhook("shopee", "SHP-ORACLE-01", provided_secret=None)

        # Resposta uniforme 401 para loja inexistente vs segredo inválido (sem oracle de enumeração)
        r_unknown = self.client.post(
            "/orders/webhook/shopee",
            headers={"X-Webhook-Secret": "qualquer-segredo"},
            json={"shop_id": "LOJA-INEXISTENTE-999", "external_order_id": "X1", "items": [{"sku": "A", "quantity": 1}]},
        )
        r_bad_secret = self.client.post(
            "/orders/webhook/shopee",
            headers={"X-Webhook-Secret": "segredo-errado"},
            json={"shop_id": "SHP-ORACLE-01", "external_order_id": "X2", "items": [{"sku": "A", "quantity": 1}]},
        )
        self.assertEqual(r_unknown.status_code, 401)
        self.assertEqual(r_bad_secret.status_code, 401)
        self.assertEqual(r_unknown.get_json()["error"], r_bad_secret.get_json()["error"])

        # Canais inválidos devem retornar 400 antes do RateLimiter (não geram 429 nem vazam buckets)
        for _ in range(35):
            r_inv = self.client.post(
                "/orders/webhook/canal_desconhecido_xyz",
                json={"shop_id": "X", "external_order_id": "Y", "items": []},
            )
            self.assertEqual(r_inv.status_code, 400)

    # ------------------------------------------------------------------
    # 8. RBAC reforçado em /orders, /integrations e /team
    # ------------------------------------------------------------------
    def test_08_rbac_orders_integrations_and_team(self):
        from app.models.user_model import User
        from app.models.store_model import Store
        from app.models.channel_connection_model import ChannelConnection

        ChannelConnection.salvar_configuracao(
            1,
            "shopee",
            status="connected",
            mode="sandbox",
            seller_external_id="SHP-OWNER-LOCK",
            access_token="tok-secreto-owner",
            api_secret="sec-secreto-owner",
        )
        store1 = Store.buscar_por_id(1)

        m1 = User(name="Gerente Um", email="m1@loja.com", store_id=1, role="manager")
        m1.set_password("senha123")
        m1.salvar()

        m2 = User(name="Gerente Dois", email="m2@loja.com", store_id=1, role="manager")
        m2.set_password("senha123")
        m2.salvar()

        op = User(name="Operador Um", email="op@loja.com", store_id=1, role="operator")
        op.set_password("senha123")
        op.salvar()

        # Operador em /orders não vê colunas financeiras nem webhook_secret
        op_client = self.app.test_client()
        self._login(op_client, "op@loja.com", "senha123")
        op_orders_html = op_client.get("/orders/").get_data(as_text=True)
        self.assertNotIn("Valor Total", op_orders_html)
        self.assertNotIn("Preço Unit.", op_orders_html)
        self.assertNotIn(store1.webhook_secret, op_orders_html)

        # Gerente em /orders NÃO recebe webhook_secret no HTML
        m1_client = self.app.test_client()
        csrf_m1 = self._login(m1_client, "m1@loja.com", "senha123")
        m1_orders_html = m1_client.get("/orders/").get_data(as_text=True)
        self.assertNotIn(store1.webhook_secret, m1_orders_html)

        # Gerente em /integrations NÃO consegue sobrescrever seller_external_id nem tokens/secrets
        m1_client.post(
            "/integrations/channel/shopee/save",
            data={
                "csrf_token": csrf_m1,
                "connect_status": "connected",
                "mode": "sandbox",
                "seller_external_id": "SHP-HIJACKED",
                "access_token": "tok-invasor",
                "api_secret": "sec-invasor",
                "auto_sync_stock": "0",
                "sandbox_latency_ms": "90",
            },
            follow_redirects=True,
        )
        conn_after = ChannelConnection.buscar_por_canal(1, "shopee")
        self.assertEqual(conn_after.seller_external_id, "SHP-OWNER-LOCK")
        self.assertEqual(conn_after.get_access_token(), "tok-secreto-owner")
        self.assertEqual(conn_after.get_api_secret(), "sec-secreto-owner")
        self.assertEqual(conn_after.sandbox_latency_ms, 90)

        # Gerente NÃO pode editar nem excluir outro gerente
        m1_client.post(
            f"/team/{m2.id}/editar",
            data={
                "csrf_token": csrf_m1,
                "name": "Hackeado",
                "email": "m2@loja.com",
                "role": "operator",
            },
            follow_redirects=True,
        )
        m2_check = User.buscar_por_id(m2.id)
        self.assertEqual(m2_check.name, "Gerente Dois")
        self.assertEqual(m2_check.role, "manager")

        m1_client.post(
            f"/team/{m2.id}/excluir",
            data={"csrf_token": csrf_m1},
            follow_redirects=True,
        )
        self.assertIsNotNone(User.buscar_por_id(m2.id))

        # Gerente NÃO pode rebaixar o próprio cargo
        m1_client.post(
            f"/team/{m1.id}/editar",
            data={
                "csrf_token": csrf_m1,
                "name": "Gerente Um",
                "email": "m1@loja.com",
                "role": "operator",
            },
            follow_redirects=True,
        )
        self.assertEqual(User.buscar_por_id(m1.id).role, "manager")

    # ------------------------------------------------------------------
    # 9. Troca de senha invalida outras sessões ativas (pwd_sig)
    # ------------------------------------------------------------------
    def test_09_password_change_invalidates_other_sessions(self):
        client_a = self.app.test_client()
        client_b = self.app.test_client()

        csrf_a = self._login(client_a, "admin@shopee.com", "admin123")
        self._login(client_b, "admin@shopee.com", "admin123")

        # Ambas ativas inicialmente
        self.assertEqual(client_a.get("/welcome").status_code, 200)
        self.assertEqual(client_b.get("/welcome").status_code, 200)

        # Sessão A troca a senha
        resp = client_a.post(
            "/profile/",
            data={
                "csrf_token": csrf_a,
                "action": "update_password",
                "current_password": "admin123",
                "new_password": "NovaSenhaForte99",
                "confirm_password": "NovaSenhaForte99",
            },
            follow_redirects=False,
        )
        self.assertEqual(resp.status_code, 302)

        # Sessão A continua autenticada; Sessão B é derrubada para /auth/login
        self.assertEqual(client_a.get("/welcome").status_code, 200)
        resp_b = client_b.get("/welcome", follow_redirects=False)
        self.assertEqual(resp_b.status_code, 302)
        self.assertIn("/auth/login", resp_b.headers.get("Location", ""))

    # ------------------------------------------------------------------
    # 10. RateLimiter cap, cadastro 429, int overflow, state machine, exclusão atômica e VaultDecryptionError
    # ------------------------------------------------------------------
    def test_10_rate_limiter_overflow_status_machine_atomic_delete_and_vault(self):
        from app.utils.helpers import RateLimiter, parse_inteiro_estrito
        from app.models.order_model import Order
        from app.models.variant_model import ProductVariant
        from app.models.product_model import Product
        from app.models.channel_connection_model import ChannelConnection
        from app.models.channel_listing_model import ChannelListing
        from app.integrations.sandbox_connector import SandboxChannelConnector
        from app.database import DatabaseConnection

        # 10a. RateLimiter limita número de chaves em memória
        rl = RateLimiter()
        rl.MAX_KEYS = 20
        for i in range(50):
            rl.permitir(f"k-{i}", limite=5, janela_segundos=60)
        self.assertLessEqual(len(rl._eventos), 20)

        # 10b. parse_inteiro_estrito bloqueia overflow 64-bit SQLite
        with self.assertRaises(ValueError):
            parse_inteiro_estrito("999999999999999999999", nome_campo="estoque")

        # 10c. Rate limit no POST /auth/cadastro (10 tentativas permitidas, 11a -> 429)
        csrf_reg = self._get_csrf(self.client, "/auth/cadastro")
        for _ in range(10):
            r = self.client.post(
                "/auth/cadastro",
                data={"csrf_token": csrf_reg, "store_name": "", "name": "", "email": "", "password": ""},
            )
            self.assertEqual(r.status_code, 200)
        r_blocked = self.client.post(
            "/auth/cadastro",
            data={"csrf_token": csrf_reg, "store_name": "", "name": "", "email": "", "password": ""},
        )
        self.assertEqual(r_blocked.status_code, 429)

        # 10d. Máquina de estados logística + exclusão atômica bloqueada com pedido
        pid, vid = self._criar_produto_teste(store_id=1, sku="SKU-FSM-01", stock=10)
        pid2, vid2 = self._criar_produto_teste(store_id=1, sku="SKU-FSM-02", stock=5)
        pedido, _ = Order.criar_pedido_com_baixa(
            store_id=1,
            channel="shopee",
            external_order_id="PED-FSM-01",
            customer_name="Comprador FSM",
            items_input=[{"sku": "SKU-FSM-01", "quantity": 1, "unit_price": 120.0}],
        )
        ok_env, _ = Order.atualizar_status(pedido.id, 1, "enviado")
        self.assertTrue(ok_env)
        ok_ent, _ = Order.atualizar_status(pedido.id, 1, "entregue")
        self.assertTrue(ok_ent)
        ok_reg1, msg_reg1 = Order.atualizar_status(pedido.id, 1, "pago")
        self.assertFalse(ok_reg1)
        self.assertIn("não permitida", msg_reg1.lower())
        ok_reg2, msg_reg2 = Order.atualizar_status(pedido.id, 1, "cancelado")
        self.assertFalse(ok_reg2)
        self.assertIn("não permitida", msg_reg2.lower())

        # Exclusão atômica de variante/produto com pedido é bloqueada
        ok_del_p, msg_p = Product.excluir_seguro(pid, 1)
        self.assertFalse(ok_del_p)
        self.assertIn("pedido", msg_p.lower())

        # Variante sem pedidos pode ser removida se houver >= 2 variações no produto
        with DatabaseConnection(immediate=True) as conn:
            conn.execute(
                """
                INSERT INTO product_variants (product_id, sku, variant_name, price, stock_quantity, min_stock, created_at)
                VALUES (?, 'SKU-FSM-02B', 'Cor B', 90.0, 4, 1, '2026-11-29 15:00:00')
                """,
                (pid2,),
            )
        ok_del_v, _ = ProductVariant.excluir_seguro(vid2, 1)
        self.assertTrue(ok_del_v)

        # 10e. VaultDecryptionError tratado sem 500 no conector live
        from app.integrations import get_connector

        ChannelConnection.salvar_configuracao(
            1, "mercadolivre", status="connected", mode="live", seller_external_id="ML-VAULT-ERR"
        )
        with DatabaseConnection(immediate=True) as conn:
            conn.execute(
                "UPDATE channel_connections SET encrypted_access_token = 'enc:v1:corrompido-invalido' WHERE store_id = 1 AND channel = 'mercadolivre'"
            )
        conn_ml = ChannelConnection.buscar_por_canal(1, "mercadolivre")
        listing_ml = ChannelListing.vincular_ou_atualizar(1, vid, "mercadolivre", "MLB-VAULT-1")
        connector = get_connector(conn_ml)
        res = connector.push_stock(listing_ml, 5)
        self.assertFalse(res.ok)
        self.assertEqual(res.error_code, "vault_decryption_error")


if __name__ == "__main__":
    unittest.main()
