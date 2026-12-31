import asyncio
import json
import logging
from datetime import timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import (
    Conversation,
    Customer,
    Escalation,
    FAQItem,
    GuardrailSetting,
    Message,
    Product,
    StoreProfile,
    utc_now,
)
from app.db.session import dispose_engine, get_session_factory, init_db
from app.logging_config import setup_logging

logger = logging.getLogger(__name__)

DEMO_PRODUCTS = [
    {
        "sku": "ACME-RUN-001",
        "name": "CloudRunner Pro",
        "category": "Running",
        "description": "Lightweight daily road running shoe with nitrogen-infused midsole foam and breathable knit upper.",
        "price": Decimal("149.00"),
        "currency": "USD",
        "stock_quantity": 18,
        "sizes": "US 7, 8, 9, 10, 11, 12",
    },
    {
        "sku": "ACME-RUN-002",
        "name": "AeroPace Marathon",
        "category": "Running",
        "description": "Carbon-plated race-day sneaker engineered for maximum energy return on half and full marathons.",
        "price": Decimal("219.99"),
        "currency": "USD",
        "stock_quantity": 2,
        "sizes": "US 8, 9, 10",
    },
    {
        "sku": "ACME-TRL-003",
        "name": "TrailBlazer GTX",
        "category": "Trail",
        "description": "Waterproof Gore-Tex trail running shoe with aggressive Vibram lugs for wet rocks and mud.",
        "price": Decimal("169.50"),
        "currency": "USD",
        "stock_quantity": 0,
        "sizes": "US 8, 9, 10, 11",
    },
    {
        "sku": "ACME-LIF-004",
        "name": "UrbanGlide Classic",
        "category": "Lifestyle",
        "description": "Minimalist full-grain leather sneaker with memory foam insole for all-day city comfort.",
        "price": Decimal("119.00"),
        "currency": "USD",
        "stock_quantity": 24,
        "sizes": "US 6, 7, 8, 9, 10, 11, 12",
    },
    {
        "sku": "ACME-LIF-005",
        "name": "CourtRetro 88",
        "category": "Lifestyle",
        "description": "Vintage basketball-inspired low-top with suede overlays and durable cupsole stitching.",
        "price": Decimal("109.00"),
        "currency": "USD",
        "stock_quantity": 9,
        "sizes": "US 7, 8, 9, 10, 11",
    },
    {
        "sku": "ACME-TRL-006",
        "name": "SummitGrip Mid",
        "category": "Trail",
        "description": "Mid-cut ankle-support hiking sneaker built for uneven alpine trails and long weekend treks.",
        "price": Decimal("159.00"),
        "currency": "USD",
        "stock_quantity": 6,
        "sizes": "US 8, 9, 10, 11, 12",
    },
    {
        "sku": "ACME-ACC-007",
        "name": "Merino Run Socks (3-Pack)",
        "category": "Accessories",
        "description": "Blister-resistant cushioned running socks woven with temperature-regulating merino wool.",
        "price": Decimal("34.00"),
        "currency": "USD",
        "stock_quantity": 45,
        "sizes": "S, M, L",
    },
    {
        "sku": "ACME-ACC-008",
        "name": "Sneaker Shield Care Kit",
        "category": "Accessories",
        "description": "Plant-based foam cleaner, soft hog-bristle brush, microfiber cloth, and water repellent spray.",
        "price": Decimal("24.50"),
        "currency": "USD",
        "stock_quantity": 31,
        "sizes": "One Size",
    },
]

DEMO_FAQS = [
    {
        "category": "Shipping",
        "question": "How long does shipping take and how much does it cost?",
        "answer": "Standard shipping takes 3–5 business days and is free on orders over $100 (otherwise $8). Express 1–2 business day shipping is available at checkout for $18.",
        "keywords": "shipping delivery time cost free express days track",
    },
    {
        "category": "Shipping",
        "question": "Do you ship internationally?",
        "answer": "Yes, we ship to over 40 countries worldwide. International delivery takes 7–12 business days, and duties or taxes are calculated at checkout.",
        "keywords": "international worldwide shipping country customs duties",
    },
    {
        "category": "Returns",
        "question": "What is your return and refund policy?",
        "answer": "Unworn sneakers in original packaging can be returned within 30 days of delivery for a full refund or free exchange. Refunds are processed to your original payment method within 5 business days after we receive the parcel.",
        "keywords": "return refund exchange policy 30 days money back",
    },
    {
        "category": "Payment",
        "question": "Which payment methods do you accept?",
        "answer": "We accept Visa, Mastercard, American Express, Apple Pay, Google Pay, and PayPal. All transactions are encrypted via SSL and PCI-DSS compliant processors.",
        "keywords": "payment card visa mastercard apple pay paypal checkout",
    },
    {
        "category": "Sizing",
        "question": "How do Acme Sneakers fit? Should I size up?",
        "answer": "All lifestyle and road running models fit true to US size. If you have wide feet or plan to wear thick socks with TrailBlazer GTX or SummitGrip Mid, we recommend going half a size up.",
        "keywords": "size fit sizing chart wide feet true to size half up",
    },
    {
        "category": "Warranty",
        "question": "Do your shoes come with a warranty?",
        "answer": "Yes, every pair of Acme Sneakers includes a 1-year limited warranty covering manufacturing defects in stitching, outsoles, and midsole bonding.",
        "keywords": "warranty defect guarantee broken repair 1 year",
    },
    {
        "category": "Care",
        "question": "How should I clean my sneakers?",
        "answer": "We recommend hand-washing with cold water and mild soap or our Sneaker Shield Care Kit, then air-drying away from direct heat. Do not machine wash or tumble dry leather or suede pairs.",
        "keywords": "clean wash care laundry leather suede maintain",
    },
    {
        "category": "Orders",
        "question": "Can I cancel or modify my order after placing it?",
        "answer": "Orders can be modified or cancelled within 1 hour of placement before our warehouse begins packing. Reach out to a human manager right away for urgent order changes.",
        "keywords": "cancel modify change order address mistake warehouse",
    },
]

DEFAULT_GUARDRAILS = [
    {
        "key": "strict_price_grounding",
        "label": "Strict Price Grounding",
        "description": "Block and replace any AI reply containing prices not verified in the product database.",
        "enabled": True,
    },
    {
        "key": "strict_stock_grounding",
        "label": "Strict Stock Verification",
        "description": "Ensure availability and quantity claims match live PostgreSQL inventory counts.",
        "enabled": True,
    },
    {
        "key": "auto_escalate_low_confidence",
        "label": "Auto-Escalate Unmatched Queries",
        "description": "Automatically route questions with no matching catalog or FAQ record to a manager.",
        "enabled": True,
    },
    {
        "key": "escalate_refund_requests",
        "label": "Escalate Refund Requests",
        "description": "Flag refund inquiries as high-priority escalations while sharing policy facts.",
        "enabled": True,
    },
    {
        "key": "fallback_on_llm_error",
        "label": "Graceful LLM Fallback",
        "description": "Return verified database facts directly if the external LLM API times out or fails.",
        "enabled": True,
    },
]


DEFAULT_STORE_PROFILE = {
    "name": "Acme Sneakers",
    "industry": "Footwear & Apparel",
    "currency": "USD",
    "welcome_message": "Ask about live prices, stock availability, sizing, shipping, or returns.",
}

PRESET_STORES = {
    "sneakers": {
        **DEFAULT_STORE_PROFILE,
        "products": DEMO_PRODUCTS,
        "faqs": DEMO_FAQS,
    },
    "electronics": {
        "name": "Nordic Audio",
        "industry": "Consumer Electronics",
        "currency": "USD",
        "welcome_message": "Ask about headphone specs, live pricing, stock levels, warranty, or shipping.",
        "products": [
            {
                "sku": "NA-HP-101",
                "name": "Fjord Studio ANC",
                "category": "Headphones",
                "description": "Wireless over-ear headphones with 42-hour battery and adaptive active noise cancellation.",
                "price": Decimal("299.00"),
                "currency": "USD",
                "stock_quantity": 14,
                "sizes": "Obsidian, Sand",
            },
            {
                "sku": "NA-EB-204",
                "name": "Pulse Mini Earbuds",
                "category": "Earbuds",
                "description": "Compact IPX5 sweat-resistant earbuds with USB-C fast charging case.",
                "price": Decimal("129.00"),
                "currency": "USD",
                "stock_quantity": 3,
                "sizes": "Graphite, Pearl",
            },
            {
                "sku": "NA-SP-302",
                "name": "Monolith Desk Speaker",
                "category": "Speakers",
                "description": "Anodized aluminum stereo monitor speaker with lossless optical input.",
                "price": Decimal("389.00"),
                "currency": "USD",
                "stock_quantity": 0,
                "sizes": "Matte Black",
            },
            {
                "sku": "NA-AC-410",
                "name": "Braided USB-C DAC Cable",
                "category": "Accessories",
                "description": "2m shielded audio cable supporting 24-bit/192kHz playback.",
                "price": Decimal("39.00"),
                "currency": "USD",
                "stock_quantity": 40,
                "sizes": "2m",
            },
        ],
        "faqs": [
            {
                "category": "Warranty",
                "question": "How long is the hardware warranty?",
                "answer": "All Nordic Audio headphones and speakers include a 2-year manufacturer warranty covering battery and driver defects.",
                "keywords": "warranty repair guarantee battery 2 year",
            },
            {
                "category": "Shipping",
                "question": "When do orders ship?",
                "answer": "Orders placed before 2 PM ship the same business day with free tracked shipping on orders over $150.",
                "keywords": "shipping delivery dispatch same day free",
            },
            {
                "category": "Returns",
                "question": "Can I test headphones and return them?",
                "answer": "Yes, you have 30 days to return audio gear in original condition with all accessories for a full refund.",
                "keywords": "return refund trial 30 days policy",
            },
        ],
    },
    "skincare": {
        "name": "Solis Botanics",
        "industry": "Skincare & Beauty",
        "currency": "USD",
        "welcome_message": "Ask about ingredients, live prices, stock status, routines, or shipping.",
        "products": [
            {
                "sku": "SB-SR-01",
                "name": "Vitamin C Brightening Serum",
                "category": "Serums",
                "description": "15% stabilized L-ascorbic acid serum with ferulic acid for daily glow.",
                "price": Decimal("48.00"),
                "currency": "USD",
                "stock_quantity": 27,
                "sizes": "30 ml",
            },
            {
                "sku": "SB-CR-02",
                "name": "Ceramide Barrier Cream",
                "category": "Moisturizers",
                "description": "Fragrance-free restorative moisturizer formulated for sensitive skin.",
                "price": Decimal("42.00"),
                "currency": "USD",
                "stock_quantity": 2,
                "sizes": "50 ml",
            },
            {
                "sku": "SB-SP-03",
                "name": "Mineral Daily SPF 50",
                "category": "Sun Care",
                "description": "Non-nano zinc oxide sunscreen with zero white cast and satin finish.",
                "price": Decimal("36.00"),
                "currency": "USD",
                "stock_quantity": 0,
                "sizes": "50 ml",
            },
        ],
        "faqs": [
            {
                "category": "Ingredients",
                "question": "Are your formulas fragrance-free and vegan?",
                "answer": "Every Solis Botanics formula is 100% vegan, cruelty-free, dermatologist-tested, and free from synthetic fragrance.",
                "keywords": "vegan fragrance sensitive ingredients cruelty free",
            },
            {
                "category": "Shipping",
                "question": "How long does delivery take?",
                "answer": "Standard delivery takes 2–4 business days and is complimentary on orders over $60.",
                "keywords": "shipping delivery time free cost",
            },
            {
                "category": "Returns",
                "question": "What if a product doesn't suit my skin?",
                "answer": "Contact us within 30 days of delivery for a free exchange or full refund, even if the bottle is gently used.",
                "keywords": "return refund exchange sensitive reaction 30 days",
            },
        ],
    },
}


async def seed_database(session: AsyncSession, include_demo_conversations: bool = True) -> dict[str, int]:
    """Idempotently seed store profile, products, FAQs, guardrail settings, and demo conversations."""
    counts = {"products": 0, "faqs": 0, "guardrails": 0, "conversations": 0}

    # 0. Store profile
    existing_profile = await session.scalar(select(StoreProfile).limit(1))
    if existing_profile is None:
        session.add(StoreProfile(**DEFAULT_STORE_PROFILE))

    # 1. Guardrail settings
    for item in DEFAULT_GUARDRAILS:
        existing = await session.scalar(
            select(GuardrailSetting).where(GuardrailSetting.key == item["key"])
        )
        if existing is None:
            session.add(GuardrailSetting(**item))
            counts["guardrails"] += 1

    # 2. Products
    product_map: dict[str, Product] = {}
    for item in DEMO_PRODUCTS:
        existing = await session.scalar(select(Product).where(Product.sku == item["sku"]))
        if existing is None:
            product = Product(**item)
            session.add(product)
            await session.flush()
            product_map[product.sku] = product
            counts["products"] += 1
        else:
            product_map[existing.sku] = existing

    # 3. FAQ items
    for item in DEMO_FAQS:
        existing = await session.scalar(
            select(FAQItem).where(FAQItem.question == item["question"])
        )
        if existing is None:
            session.add(FAQItem(**item))
            counts["faqs"] += 1

    await session.flush()

    # 4. Demo conversations & escalations (only if none exist yet)
    if include_demo_conversations:
        existing_convs = await session.scalar(select(func.count(Conversation.id)))
        if (existing_convs or 0) == 0:
            now = utc_now()
            cloudrunner = product_map["ACME-RUN-001"]
            aeropace = product_map["ACME-RUN-002"]
            trailblazer = product_map["ACME-TRL-003"]
            urbanglide = product_map["ACME-LIF-004"]

            demo_threads = [
                {
                    "external_id": "tg_100101",
                    "channel": "telegram",
                    "username": "sarah_m",
                    "full_name": "Sarah Miller",
                    "subject": "CloudRunner Pro price & sizing",
                    "status": "resolved",
                    "handler_type": "ai",
                    "last_intent": "product_inquiry",
                    "days_ago": 4,
                    "messages": [
                        ("customer", "Hi! How much is the CloudRunner Pro and is it in stock?", None, None, None, False, None, 12),
                        (
                            "assistant",
                            "The CloudRunner Pro (SKU ACME-RUN-001) is $149.00 and currently in stock with 18 units available in sizes US 7, 8, 9, 10, 11, 12.",
                            "product_inquiry",
                            0.94,
                            [cloudrunner.id],
                            False,
                            310,
                            11,
                        ),
                        ("customer", "Great, thanks! I'll order US 9.", "greeting", None, None, False, None, 5),
                    ],
                },
                {
                    "external_id": "tg_100102",
                    "channel": "telegram",
                    "username": "mike_ross",
                    "full_name": "Mike Ross",
                    "subject": "TrailBlazer GTX stock check",
                    "status": "open",
                    "handler_type": "ai",
                    "last_intent": "product_inquiry",
                    "days_ago": 2,
                    "messages": [
                        ("customer", "Do you have the TrailBlazer GTX in stock right now?", None, None, None, False, None, 8),
                        (
                            "assistant",
                            "TrailBlazer GTX (SKU ACME-TRL-003) is priced at $169.50, but it is currently out of stock (0 units available). Would you like me to connect you with a manager about restock dates?",
                            "product_inquiry",
                            0.93,
                            [trailblazer.id],
                            False,
                            280,
                            7,
                        ),
                    ],
                },
                {
                    "external_id": "tg_100103",
                    "channel": "telegram",
                    "username": "alex_chen",
                    "full_name": "Alex Chen",
                    "subject": "Refund request for order #4821",
                    "status": "escalated",
                    "handler_type": "human",
                    "last_intent": "refund_request",
                    "days_ago": 1,
                    "escalation": {
                        "reason": "High-priority refund request flagged by guardrail policy",
                        "trigger_message": "I need a refund on order #4821, please connect me with a manager.",
                        "status": "open",
                        "priority": "high",
                        "notified_telegram": False,
                    },
                    "messages": [
                        ("customer", "I need a refund on order #4821, please connect me with a manager.", None, None, None, False, None, 3),
                        (
                            "assistant",
                            "I've escalated your refund request to our support manager as high priority. For reference: unworn sneakers can be returned within 30 days of delivery for a full refund processed within 5 business days.",
                            "refund_request",
                            0.96,
                            None,
                            False,
                            245,
                            2,
                        ),
                    ],
                },
                {
                    "external_id": "web_demo_104",
                    "channel": "web_simulator",
                    "username": "elena_k",
                    "full_name": "Elena Kim",
                    "subject": "Shipping speed & free threshold",
                    "status": "resolved",
                    "handler_type": "ai",
                    "last_intent": "faq_question",
                    "days_ago": 3,
                    "messages": [
                        ("customer", "How long does standard shipping take?", None, None, None, False, None, 15),
                        (
                            "assistant",
                            "Standard shipping takes 3–5 business days and is free on orders over $100 (otherwise $8). Express 1–2 business day shipping is available for $18.",
                            "faq_question",
                            0.95,
                            None,
                            False,
                            195,
                            14,
                        ),
                    ],
                },
                {
                    "external_id": "tg_100105",
                    "channel": "telegram",
                    "username": "david_b",
                    "full_name": "David Brooks",
                    "subject": "AeroPace Marathon low stock & UrbanGlide",
                    "status": "open",
                    "handler_type": "ai",
                    "last_intent": "product_inquiry",
                    "days_ago": 0,
                    "escalation": {
                        "reason": "Order modification inquiry resolved by manager",
                        "trigger_message": "Can I switch size on my AeroPace order?",
                        "status": "resolved",
                        "priority": "normal",
                        "manager_notes": "Updated size from US 9 to US 10 before warehouse dispatch.",
                        "notified_telegram": False,
                    },
                    "messages": [
                        ("customer", "How many pairs of AeroPace Marathon are left? And what's the price of UrbanGlide Classic?", None, None, None, False, None, 0),
                        (
                            "assistant",
                            "AeroPace Marathon (SKU ACME-RUN-002) is $219.99 with only 2 units left in stock (US 8, 9, 10). UrbanGlide Classic (SKU ACME-LIF-004) is $119.00 with 24 units available.",
                            "product_inquiry",
                            0.92,
                            [aeropace.id, urbanglide.id],
                            False,
                            340,
                            0,
                        ),
                    ],
                },
            ]

            for thread in demo_threads:
                base_time = now - timedelta(days=thread["days_ago"])
                customer = Customer(
                    external_id=thread["external_id"],
                    channel=thread["channel"],
                    username=thread["username"],
                    full_name=thread["full_name"],
                    created_at=base_time,
                    last_seen_at=base_time,
                )
                session.add(customer)
                await session.flush()

                conversation = Conversation(
                    customer_id=customer.id,
                    status=thread["status"],
                    handler_type=thread["handler_type"],
                    last_intent=thread["last_intent"],
                    subject=thread["subject"],
                    created_at=base_time,
                    updated_at=base_time,
                )
                session.add(conversation)
                await session.flush()

                for role, content, intent, conf, prod_ids, was_fb, latency, mins_ago in thread["messages"]:
                    msg_time = base_time - timedelta(minutes=mins_ago)
                    session.add(
                        Message(
                            conversation_id=conversation.id,
                            sender_role=role,
                            content=content,
                            detected_intent=intent,
                            confidence=conf,
                            grounded_product_ids=json.dumps(prod_ids) if prod_ids else None,
                            was_fallback=was_fb,
                            latency_ms=latency,
                            created_at=msg_time,
                        )
                    )

                esc_data = thread.get("escalation")
                if esc_data:
                    session.add(
                        Escalation(
                            conversation_id=conversation.id,
                            customer_id=customer.id,
                            reason=esc_data["reason"],
                            trigger_message=esc_data["trigger_message"],
                            status=esc_data["status"],
                            priority=esc_data["priority"],
                            manager_notes=esc_data.get("manager_notes"),
                            notified_telegram=esc_data.get("notified_telegram", False),
                            created_at=base_time,
                            resolved_at=base_time if esc_data["status"] == "resolved" else None,
                        )
                    )

                counts["conversations"] += 1

    await session.commit()
    return counts


async def main() -> None:
    setup_logging()
    await init_db()
    factory = get_session_factory()
    async with factory() as session:
        counts = await seed_database(session)
        logger.info("Seed complete: %s", counts)
    await dispose_engine()


if __name__ == "__main__":
    asyncio.run(main())
