from app.integrations.channels import (
    AliExpressConnector,
    AmazonConnector,
    MercadoLivreConnector,
    SheinConnector,
    ShopeeConnector,
    TikTokShopConnector,
)

CONNECTOR_CLASSES = {
    "aliexpress": AliExpressConnector,
    "amazon": AmazonConnector,
    "mercadolivre": MercadoLivreConnector,
    "shein": SheinConnector,
    "shopee": ShopeeConnector,
    "tiktok": TikTokShopConnector,
}


def get_connector(connection):
    """Retorna a instância do conector específico para o canal configurado."""
    canal = (getattr(connection, "channel", "") or "").strip().lower()
    cls = CONNECTOR_CLASSES.get(canal)
    if not cls:
        raise ValueError(f"Nenhum conector registrado para o canal '{canal}'.")
    return cls(connection)
