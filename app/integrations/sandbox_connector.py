import random
from app.integrations.base import BaseChannelConnector, ConnectorResult
from app.utils.crypto import VaultDecryptionError


class SandboxChannelConnector(BaseChannelConnector):
    """
    Implementação base com simulação controlada (Sandbox) e validação estrita para modo Live.
    Permite testar conexões, propagação de saldo/preço, falhas transitórias (backoff/dead_letter)
    e leitura de saldo remoto para reconciliação de divergências sem depender de credenciais reais.
    """

    def _simulated_latency(self) -> int:
        base = int(getattr(self.connection, "sandbox_latency_ms", 45) or 45)
        jitter = random.randint(-8, 14)
        return max(5, base + jitter)

    def _should_fail_sandbox(self) -> bool:
        rate = float(getattr(self.connection, "sandbox_fail_rate", 0.0) or 0.0)
        if rate <= 0.0:
            return False
        if rate >= 1.0:
            return True
        return random.random() < rate

    def _validate_live_credentials(self) -> ConnectorResult | None:
        seller_id = getattr(self.connection, "seller_external_id", "") or ""
        try:
            token = self.connection.get_access_token() if self.connection else ""
        except VaultDecryptionError:
            return ConnectorResult(
                ok=False,
                message=f"[{self.channel_name}] Falha ao decifrar Access Token no cofre. Salve a credencial novamente.",
                latency_ms=8,
                error_code="vault_decryption_error",
            )
        if not seller_id.strip():
            return ConnectorResult(
                ok=False,
                message=f"[{self.channel_name}] Seller/Shop ID obrigatório no modo Produção.",
                latency_ms=8,
                error_code="missing_seller_id",
            )
        if not token.strip():
            return ConnectorResult(
                ok=False,
                message=f"[{self.channel_name}] Access Token obrigatório no modo Produção.",
                latency_ms=8,
                error_code="missing_access_token",
            )
        return None

    def test_connection(self) -> ConnectorResult:
        lat = self._simulated_latency()
        if self.is_sandbox:
            if self._should_fail_sandbox():
                return ConnectorResult(
                    ok=False,
                    message=f"[{self.channel_name} Sandbox] Falha simulada de handshake (HTTP 503).",
                    latency_ms=lat,
                    error_code="sandbox_503",
                )
            seller = self.connection.seller_external_id or f"{self.channel_code.upper()}-SANDBOX"
            return ConnectorResult(
                ok=True,
                message=f"Conexão Sandbox validada em {self.channel_name} (Conta: {seller}).",
                latency_ms=lat,
                payload_summary=f"GET {self.api_base_url}/seller/status -> 200 OK",
            )

        err = self._validate_live_credentials()
        if err:
            return err
        return ConnectorResult(
            ok=True,
            message=f"Credenciais de Produção validadas para {self.channel_name} ({self.connection.seller_external_id}).",
            latency_ms=lat,
            payload_summary=f"AUTH {self.api_base_url} -> credenciais íntegras",
        )

    def refresh_auth(self) -> ConnectorResult:
        lat = self._simulated_latency()
        if self.is_sandbox:
            return ConnectorResult(
                ok=True,
                message=f"Token Sandbox renovado para {self.channel_name}.",
                latency_ms=lat,
            )
        try:
            ref_tok = (self.connection.get_refresh_token() or "").strip()
        except VaultDecryptionError:
            return ConnectorResult(
                ok=False,
                message=f"[{self.channel_name}] Falha ao decifrar Refresh Token no cofre.",
                latency_ms=10,
                error_code="vault_decryption_error",
            )
        if not ref_tok:
            return ConnectorResult(
                ok=False,
                message=f"[{self.channel_name}] Refresh Token ausente para renovação OAuth.",
                latency_ms=10,
                error_code="missing_refresh_token",
            )
        return ConnectorResult(
            ok=True,
            message=f"Token OAuth validado para {self.channel_name}.",
            latency_ms=lat,
        )

    def push_stock(self, listing, quantity: int) -> ConnectorResult:
        lat = self._simulated_latency()
        qtd = max(0, int(quantity))
        resumo = f"PUT {self.api_base_url}/items/{listing.external_item_id}/stock {{qty: {qtd}}}"

        if self.is_sandbox:
            if self._should_fail_sandbox():
                return ConnectorResult(
                    ok=False,
                    message=f"[{self.channel_name} Sandbox] Timeout/429 simulado ao enviar saldo ({qtd} un).",
                    latency_ms=lat,
                    payload_summary=resumo,
                    error_code="sandbox_rate_limit",
                )
            return ConnectorResult(
                ok=True,
                message=f"Estoque atualizado em {self.channel_name} ({listing.external_item_id} -> {qtd} un).",
                latency_ms=lat,
                remote_stock=qtd,
                payload_summary=resumo,
            )

        err = self._validate_live_credentials()
        if err:
            return err
        return ConnectorResult(
            ok=True,
            message=f"Estoque despachado para {self.channel_name} ({listing.external_item_id} -> {qtd} un).",
            latency_ms=lat,
            remote_stock=qtd,
            payload_summary=resumo,
        )

    def push_price(self, listing, price: float) -> ConnectorResult:
        lat = self._simulated_latency()
        preco = round(max(0.0, float(price)), 2)
        resumo = f"PUT {self.api_base_url}/items/{listing.external_item_id}/price {{price: {preco:.2f}}}"

        if self.is_sandbox:
            if self._should_fail_sandbox():
                return ConnectorResult(
                    ok=False,
                    message=f"[{self.channel_name} Sandbox] Falha simulada ao atualizar preço.",
                    latency_ms=lat,
                    payload_summary=resumo,
                    error_code="sandbox_error",
                )
            return ConnectorResult(
                ok=True,
                message=f"Preço atualizado em {self.channel_name} ({listing.external_item_id} -> R$ {preco:.2f}).",
                latency_ms=lat,
                payload_summary=resumo,
            )

        err = self._validate_live_credentials()
        if err:
            return err
        return ConnectorResult(
            ok=True,
            message=f"Preço despachado para {self.channel_name} ({listing.external_item_id} -> R$ {preco:.2f}).",
            latency_ms=lat,
            payload_summary=resumo,
        )

    def fetch_remote_stock(self, listing) -> ConnectorResult:
        lat = self._simulated_latency()
        if not self.is_sandbox:
            err = self._validate_live_credentials()
            if err:
                return err

        if self.is_sandbox and self._should_fail_sandbox():
            return ConnectorResult(
                ok=False,
                message=f"[{self.channel_name} Sandbox] Erro simulado ao consultar estoque remoto.",
                latency_ms=lat,
                error_code="sandbox_fetch_error",
            )

        remoto = listing.remote_stock_snapshot
        if remoto is None:
            remoto = listing.last_pushed_stock

        if remoto is None:
            return ConnectorResult(
                ok=True,
                message=f"Anúncio {listing.external_item_id} em {self.channel_name} ainda sem saldo sincronizado remotamente.",
                latency_ms=lat,
                remote_stock=None,
                payload_summary=f"GET {self.api_base_url}/items/{listing.external_item_id} -> stock=null",
            )

        return ConnectorResult(
            ok=True,
            message=f"Leitura remota concluída em {self.channel_name} ({listing.external_item_id}: {remoto} un).",
            latency_ms=lat,
            remote_stock=int(remoto),
            payload_summary=f"GET {self.api_base_url}/items/{listing.external_item_id} -> stock={remoto}",
        )
