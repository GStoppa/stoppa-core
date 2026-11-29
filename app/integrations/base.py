from dataclasses import dataclass
from typing import Optional


class ConnectorError(Exception):
    """Exceção de comunicação ou autenticação em conectores de marketplace."""


@dataclass
class ConnectorResult:
    ok: bool
    message: str
    latency_ms: int = 0
    remote_stock: Optional[int] = None
    payload_summary: Optional[str] = None
    error_code: Optional[str] = None


class BaseChannelConnector:
    channel_code: str = ""
    channel_name: str = ""
    api_base_url: str = ""

    def __init__(self, connection):
        self.connection = connection

    @property
    def is_sandbox(self) -> bool:
        return getattr(self.connection, "mode", "sandbox") == "sandbox"

    def test_connection(self) -> ConnectorResult:
        raise NotImplementedError

    def refresh_auth(self) -> ConnectorResult:
        raise NotImplementedError

    def push_stock(self, listing, quantity: int) -> ConnectorResult:
        raise NotImplementedError

    def push_price(self, listing, price: float) -> ConnectorResult:
        raise NotImplementedError

    def fetch_remote_stock(self, listing) -> ConnectorResult:
        raise NotImplementedError

    def parse_webhook(self, headers: dict, payload: dict) -> dict:
        """
        Normaliza um payload de webhook recebido para o contrato interno de Order:
        {
            "external_order_id": str,
            "customer_name": str,
            "customer_document": Optional[str],
            "status": str,
            "notes": Optional[str],
            "items": [{"sku": str, "variant_id": Optional[int], "quantity": int, "unit_price": Optional[float]}]
        }
        """
        customer_block = payload.get("customer") if isinstance(payload.get("customer"), dict) else {}
        return {
            "external_order_id": (
                payload.get("external_order_id")
                or payload.get("order_id")
                or payload.get("order_sn")
            ),
            "customer_name": (
                payload.get("customer_name")
                or customer_block.get("name")
                or f"Cliente {self.channel_name or 'Marketplace'}"
            ),
            "customer_document": payload.get("customer_document") or customer_block.get("document"),
            "status": payload.get("status") or "pago",
            "notes": payload.get("notes"),
            "items": payload.get("items") or [],
        }
