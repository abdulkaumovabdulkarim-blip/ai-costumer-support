import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

from app.db.models import FAQItem, Product

PRICE_PATTERNS = [
    re.compile(r"(?:\$|€|£|₽)\s*(\d+(?:[.,]\d{1,2})?)"),
    re.compile(r"\b(\d+(?:[.,]\d{1,2})?)\s*(?:USD|EUR|GBP|RUB)\b", re.IGNORECASE),
]

STOCK_CLAIM_PATTERN = re.compile(
    r"\b(\d+)\s*(?:units?|pairs?|pieces?|items?|pcs)?\s*(?:in stock|left|available|remaining)\b",
    re.IGNORECASE,
)


def _normalize_decimal(raw: str) -> Decimal | None:
    cleaned = raw.strip().replace(",", ".")
    try:
        return Decimal(cleaned).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        return None


def _extract_decimals_from_text(text: str) -> set[Decimal]:
    values: set[Decimal] = set()
    if not text:
        return values
    for match in re.findall(r"\b\d+(?:[.,]\d{1,2})?\b", text):
        dec = _normalize_decimal(match)
        if dec is not None:
            values.add(dec)
    return values


@dataclass
class GuardrailResult:
    is_valid: bool
    reasons: list[str] = field(default_factory=list)


class GuardrailsValidator:
    """Prevents AI replies from inventing prices, stock counts, or availability."""

    def validate_reply(
        self,
        reply_text: str,
        products: list[Product],
        faqs: list[FAQItem],
        customer_message: str = "",
        strict_price: bool = True,
        strict_stock: bool = True,
    ) -> GuardrailResult:
        reasons: list[str] = []

        valid_prices: set[Decimal] = set()
        valid_stocks: set[int] = set()
        valid_numbers: set[Decimal] = set()

        for product in products:
            price_dec = _normalize_decimal(str(product.price))
            if price_dec is not None:
                valid_prices.add(price_dec)
                valid_numbers.add(price_dec)
            valid_stocks.add(int(product.stock_quantity))
            valid_numbers.add(Decimal(int(product.stock_quantity)).quantize(Decimal("0.01")))
            valid_numbers.update(_extract_decimals_from_text(product.sizes or ""))
            valid_numbers.update(_extract_decimals_from_text(product.description or ""))
            valid_numbers.update(_extract_decimals_from_text(product.sku or ""))

        for faq in faqs:
            faq_nums = _extract_decimals_from_text(f"{faq.question} {faq.answer}")
            valid_prices.update(faq_nums)
            valid_numbers.update(faq_nums)

        customer_nums = _extract_decimals_from_text(customer_message)
        valid_prices.update(customer_nums)
        valid_numbers.update(customer_nums)

        if strict_price:
            claimed_prices: list[Decimal] = []
            for pattern in PRICE_PATTERNS:
                for raw in pattern.findall(reply_text):
                    dec = _normalize_decimal(raw)
                    if dec is not None:
                        claimed_prices.append(dec)
            for claimed in claimed_prices:
                if claimed not in valid_prices:
                    reasons.append(
                        f"Unverified price claim detected: {claimed} is not in retrieved DB facts."
                    )

        if strict_stock:
            for raw_qty in STOCK_CLAIM_PATTERN.findall(reply_text):
                qty = int(raw_qty)
                if qty not in valid_stocks and Decimal(qty).quantize(Decimal("0.01")) not in valid_numbers:
                    reasons.append(
                        f"Unverified stock quantity claim detected: {qty} does not match DB inventory."
                    )

            # Catch direct contradiction when all matched products are out of stock
            if products and all(p.stock_quantity == 0 for p in products):
                lowered = reply_text.lower()
                claims_in_stock = "in stock" in lowered
                negated = (
                    "out of stock" in lowered
                    or "not in stock" in lowered
                    or "no longer in stock" in lowered
                    or "currently unavailable" in lowered
                )
                if claims_in_stock and not negated:
                    reasons.append(
                        "Availability contradiction: reply claims item is in stock, but DB stock is 0."
                    )

        return GuardrailResult(is_valid=len(reasons) == 0, reasons=reasons)

    def build_deterministic_fallback(
        self,
        products: list[Product],
        faqs: list[FAQItem],
    ) -> str:
        """Build a polite, 100% database-grounded answer without LLM generation."""
        parts: list[str] = []

        if products:
            if len(products) == 1:
                p = products[0]
                stock_text = (
                    f"In stock ({p.stock_quantity} units available)"
                    if p.stock_quantity > 5
                    else (
                        f"Low stock (only {p.stock_quantity} units left)"
                        if p.stock_quantity > 0
                        else "Currently out of stock (0 units available)"
                    )
                )
                line = f"**{p.name}** (SKU: {p.sku})\n• Price: {self._format_price(p.price, p.currency)}\n• Availability: {stock_text}"
                if p.sizes:
                    line += f"\n• Sizes: {p.sizes}"
                if p.description:
                    line += f"\n• Details: {p.description}"
                parts.append(line)
            else:
                lines = ["Here is the verified information from our live catalog:"]
                for p in products:
                    stock_label = (
                        f"In stock ({p.stock_quantity} left)"
                        if p.stock_quantity > 0
                        else "Out of stock (0 left)"
                    )
                    size_part = f" | Sizes: {p.sizes}" if p.sizes else ""
                    lines.append(
                        f"• **{p.name}** ({p.sku}): {self._format_price(p.price, p.currency)} — {stock_label}{size_part}"
                    )
                parts.append("\n".join(lines))

        if faqs:
            if len(faqs) == 1:
                parts.append(faqs[0].answer)
            else:
                lines = ["Here is what our store policy says:"]
                for faq in faqs:
                    lines.append(f"• **{faq.question}**\n  {faq.answer}")
                parts.append("\n".join(lines))

        if not parts:
            return (
                "I couldn't find verified information matching your question in our catalog or FAQ. "
                "Let me connect you with a human manager who can assist you directly."
            )

        return "\n\n".join(parts)

    @staticmethod
    def _format_price(price: Decimal, currency: str) -> str:
        symbol = {"USD": "$", "EUR": "€", "GBP": "£", "RUB": "₽"}.get(currency.upper(), "")
        formatted = f"{Decimal(price):.2f}"
        if symbol:
            return f"{symbol}{formatted}"
        return f"{formatted} {currency.upper()}"
