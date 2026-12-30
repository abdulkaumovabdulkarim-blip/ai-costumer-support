from decimal import Decimal

from app.db.models import FAQItem, Product
from app.services.guardrails import GuardrailsValidator


def _make_product(price: str = "149.00", stock: int = 18) -> Product:
    return Product(
        id=1,
        sku="ACME-RUN-001",
        name="CloudRunner Pro",
        category="Running",
        description="Lightweight running shoe",
        price=Decimal(price),
        currency="USD",
        stock_quantity=stock,
        sizes="US 8, 9, 10",
    )


def _make_faq() -> FAQItem:
    return FAQItem(
        id=1,
        category="Returns",
        question="What is your return policy?",
        answer="Returns are accepted within 30 days for a full refund.",
        keywords="return refund",
    )


def test_accepts_grounded_price_and_stock():
    validator = GuardrailsValidator()
    product = _make_product(price="149.00", stock=18)
    result = validator.validate_reply(
        reply_text="The CloudRunner Pro is $149 and we currently have 18 units in stock.",
        products=[product],
        faqs=[],
    )
    assert result.is_valid is True
    assert result.reasons == []


def test_rejects_hallucinated_price():
    validator = GuardrailsValidator()
    product = _make_product(price="149.00", stock=18)
    result = validator.validate_reply(
        reply_text="Good news! The CloudRunner Pro is on sale for $99.99 today.",
        products=[product],
        faqs=[],
    )
    assert result.is_valid is False
    assert any("99.99" in r for r in result.reasons)


def test_rejects_hallucinated_stock_count():
    validator = GuardrailsValidator()
    product = _make_product(price="149.00", stock=2)
    result = validator.validate_reply(
        reply_text="We have 50 units in stock right now at $149.00!",
        products=[product],
        faqs=[],
    )
    assert result.is_valid is False
    assert any("50" in r for r in result.reasons)


def test_rejects_out_of_stock_contradiction():
    validator = GuardrailsValidator()
    product = _make_product(price="169.50", stock=0)
    result = validator.validate_reply(
        reply_text="Yes, TrailBlazer GTX is in stock for $169.50!",
        products=[product],
        faqs=[],
    )
    assert result.is_valid is False
    assert any("contradiction" in r.lower() for r in result.reasons)


def test_deterministic_fallback_contains_exact_db_facts():
    validator = GuardrailsValidator()
    product = _make_product(price="149.00", stock=0)
    faq = _make_faq()

    fallback = validator.build_deterministic_fallback([product], [faq])
    assert "CloudRunner Pro" in fallback
    assert "$149.00" in fallback
    assert "out of stock" in fallback.lower()
    assert "30 days" in fallback
