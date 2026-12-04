from app.integrations.sandbox_connector import SandboxChannelConnector


def _extract_amount(raw_price):
    val = raw_price
    if isinstance(raw_price, dict):
        val = raw_price.get("Amount") if "Amount" in raw_price else raw_price.get("amount")
    if val is None or isinstance(val, bool):
        return None
    try:
        return round(float(str(val).strip().replace(",", ".")), 2)
    except (ValueError, TypeError):
        return val


class AliExpressConnector(SandboxChannelConnector):
    channel_code = "aliexpress"
    channel_name = "AliExpress"
    api_base_url = "https://api-sg.aliexpress.com/sync"

    def parse_webhook(self, headers: dict, payload: dict) -> dict:
        base = super().parse_webhook(headers, payload)
        if not base["external_order_id"] and payload.get("trade_order_id"):
            base["external_order_id"] = str(payload["trade_order_id"])
        if not base["items"] and isinstance(payload.get("child_order_list"), list):
            base["items"] = [
                {
                    "sku": it.get("sku_code"),
                    "external_item_id": str(it["product_id"]) if it.get("product_id") is not None else None,
                    "quantity": it.get("product_count", 1),
                    "unit_price": _extract_amount(it.get("product_price")),
                }
                for it in payload["child_order_list"]
            ]
        return base


class AmazonConnector(SandboxChannelConnector):
    channel_code = "amazon"
    channel_name = "Amazon"
    api_base_url = "https://sellingpartnerapi-na.amazon.com"

    def parse_webhook(self, headers: dict, payload: dict) -> dict:
        base = super().parse_webhook(headers, payload)
        if not base["external_order_id"] and payload.get("AmazonOrderId"):
            base["external_order_id"] = str(payload["AmazonOrderId"])
        if not base["items"] and isinstance(payload.get("OrderItems"), list):
            base["items"] = [
                {
                    "sku": it.get("SellerSKU"),
                    "external_item_id": str(it["ASIN"]) if it.get("ASIN") is not None else None,
                    "quantity": it.get("QuantityOrdered", 1),
                    "unit_price": _extract_amount(it.get("ItemPrice")),
                }
                for it in payload["OrderItems"]
            ]
        return base


class MercadoLivreConnector(SandboxChannelConnector):
    channel_code = "mercadolivre"
    channel_name = "Mercado Livre"
    api_base_url = "https://api.mercadolibre.com"

    def parse_webhook(self, headers: dict, payload: dict) -> dict:
        base = super().parse_webhook(headers, payload)
        if not base["external_order_id"] and payload.get("id"):
            base["external_order_id"] = f"MLB-{payload['id']}"
        buyer = payload.get("buyer") if isinstance(payload.get("buyer"), dict) else {}
        if buyer.get("nickname") and not payload.get("customer_name"):
            base["customer_name"] = buyer["nickname"]
        if not base["items"] and isinstance(payload.get("order_items"), list):
            items = []
            for it in payload["order_items"]:
                item_obj = it.get("item") if isinstance(it.get("item"), dict) else {}
                items.append(
                    {
                        "sku": item_obj.get("seller_sku") or it.get("sku"),
                        "external_item_id": str(item_obj["id"]) if item_obj.get("id") is not None else None,
                        "quantity": it.get("quantity", 1),
                        "unit_price": _extract_amount(it.get("unit_price")),
                    }
                )
            base["items"] = items
        return base


class SheinConnector(SandboxChannelConnector):
    channel_code = "shein"
    channel_name = "Shein"
    api_base_url = "https://openapi.sheincorp.com"

    def parse_webhook(self, headers: dict, payload: dict) -> dict:
        base = super().parse_webhook(headers, payload)
        if not base["external_order_id"] and payload.get("orderNo"):
            base["external_order_id"] = str(payload["orderNo"])
        if not base["items"] and isinstance(payload.get("orderGoodsInfoList"), list):
            base["items"] = [
                {
                    "sku": it.get("sellerSku"),
                    "external_item_id": str(it["goodsSn"]) if it.get("goodsSn") is not None else None,
                    "quantity": it.get("goodsNum", 1),
                    "unit_price": _extract_amount(it.get("sellerCurrencyPrice")),
                }
                for it in payload["orderGoodsInfoList"]
            ]
        return base


class ShopeeConnector(SandboxChannelConnector):
    channel_code = "shopee"
    channel_name = "Shopee"
    api_base_url = "https://partner.shopeemobile.com/api/v2"

    def parse_webhook(self, headers: dict, payload: dict) -> dict:
        base = super().parse_webhook(headers, payload)
        if not base["items"] and isinstance(payload.get("item_list"), list):
            base["items"] = [
                {
                    "sku": it.get("model_sku") or it.get("item_sku"),
                    "external_item_id": str(it["item_id"]) if it.get("item_id") is not None else None,
                    "quantity": it.get("model_quantity_purchased", 1),
                    "unit_price": _extract_amount(it.get("model_discounted_price")),
                }
                for it in payload["item_list"]
            ]
        return base


class TikTokShopConnector(SandboxChannelConnector):
    channel_code = "tiktok"
    channel_name = "TikTok Shop"
    api_base_url = "https://open-api.tiktokglobalshop.com"

    def parse_webhook(self, headers: dict, payload: dict) -> dict:
        base = super().parse_webhook(headers, payload)
        if not base["items"] and isinstance(payload.get("line_items"), list):
            base["items"] = [
                {
                    "sku": it.get("seller_sku"),
                    "external_item_id": str(it["product_id"]) if it.get("product_id") is not None else None,
                    "quantity": it.get("quantity", 1),
                    "unit_price": _extract_amount(it.get("sale_price")),
                }
                for it in payload["line_items"]
            ]
        return base
