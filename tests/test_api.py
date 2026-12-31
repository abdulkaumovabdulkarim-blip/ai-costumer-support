from httpx import AsyncClient


async def test_health_endpoint(client: AsyncClient):
    resp = await client.get("/api/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["database"] == "connected"


async def test_products_crud_and_error_handling(client: AsyncClient):
    # List seeded products
    resp = await client.get("/api/products")
    assert resp.status_code == 200
    assert len(resp.json()) >= 8

    # Create new product
    payload = {
        "sku": "ACME-TEST-999",
        "name": "Velocity Knit Test",
        "category": "Running",
        "description": "Fast trainer",
        "price": "139.00",
        "currency": "USD",
        "stock_quantity": 12,
        "sizes": "US 8, 9, 10",
        "is_active": True,
    }
    create_resp = await client.post("/api/products", json=payload)
    assert create_resp.status_code == 201
    created = create_resp.json()
    prod_id = created["id"]
    assert created["stock_status"] == "in_stock"

    # Duplicate SKU -> 409
    dup_resp = await client.post("/api/products", json=payload)
    assert dup_resp.status_code == 409
    assert dup_resp.json()["error"]["code"] == "conflict"

    # Update product stock to 0
    upd_resp = await client.put(
        f"/api/products/{prod_id}", json={"stock_quantity": 0, "price": "129.00"}
    )
    assert upd_resp.status_code == 200
    assert upd_resp.json()["stock_status"] == "out_of_stock"

    # Validation error -> 422
    bad_resp = await client.put(f"/api/products/{prod_id}", json={"price": "-5.00"})
    assert bad_resp.status_code == 422
    assert bad_resp.json()["error"]["code"] == "validation_error"

    # Delete product
    del_resp = await client.delete(f"/api/products/{prod_id}")
    assert del_resp.status_code == 204

    # Fetch deleted -> 404
    missing_resp = await client.get(f"/api/products/{prod_id}")
    assert missing_resp.status_code == 404


async def test_faq_crud(client: AsyncClient):
    create_resp = await client.post(
        "/api/faq",
        json={
            "category": "Discounts",
            "question": "Do you offer student discounts?",
            "answer": "Yes, verified students receive 10% off full-price sneakers.",
            "keywords": "student discount promo",
        },
    )
    assert create_resp.status_code == 201
    faq_id = create_resp.json()["id"]

    upd_resp = await client.put(f"/api/faq/{faq_id}", json={"category": "Promotions"})
    assert upd_resp.status_code == 200
    assert upd_resp.json()["category"] == "Promotions"

    del_resp = await client.delete(f"/api/faq/{faq_id}")
    assert del_resp.status_code == 204


async def test_chat_simulator_and_analytics_flow(client: AsyncClient):
    sim_resp = await client.post(
        "/api/chat/simulate",
        json={"message": "How much is the CloudRunner Pro?"},
    )
    assert sim_resp.status_code == 200
    sim = sim_resp.json()
    assert "$149.00" in sim["reply"]
    conv_id = sim["conversation_id"]

    # Conversation detail includes grounded product card
    detail_resp = await client.get(f"/api/conversations/{conv_id}")
    assert detail_resp.status_code == 200
    detail = detail_resp.json()
    assert len(detail["messages"]) == 2
    assert detail["messages"][1]["grounded_products"][0]["sku"] == "ACME-RUN-001"

    # Manager reply switches handler_type to human
    reply_resp = await client.post(
        f"/api/conversations/{conv_id}/reply",
        json={"content": "Hi! Let me reserve US 9 for you."},
    )
    assert reply_resp.status_code == 200
    assert reply_resp.json()["sender_role"] == "manager"

    # Analytics overview reflects live counts
    analytics_resp = await client.get("/api/analytics/overview")
    assert analytics_resp.status_code == 200
    analytics = analytics_resp.json()
    assert analytics["total_conversations"] >= 6
    assert len(analytics["volume_series"]) == 7


async def test_guardrail_toggle_and_escalation_update(client: AsyncClient):
    g_resp = await client.patch(
        "/api/guardrails/strict_price_grounding", json={"enabled": False}
    )
    assert g_resp.status_code == 200
    assert g_resp.json()["enabled"] is False

    # Restore enabled
    await client.patch("/api/guardrails/strict_price_grounding", json={"enabled": True})

    esc_list = (await client.get("/api/escalations?status=open")).json()
    assert len(esc_list) >= 1
    esc_id = esc_list[0]["id"]

    upd = await client.patch(
        f"/api/escalations/{esc_id}",
        json={"status": "resolved", "manager_notes": "Handled refund", "resolve_conversation": True},
    )
    assert upd.status_code == 200
    assert upd.json()["status"] == "resolved"
    assert upd.json()["resolved_at"] is not None


def test_vercel_config_defaults_and_postgres_normalization(monkeypatch):
    from app.config import Settings

    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("VERCEL", "1")
    vercel_settings = Settings(_env_file=None)
    assert vercel_settings.database_url == "sqlite+aiosqlite:////tmp/support_demo.db"

    pg_settings = Settings(_env_file=None, database_url="postgres://user:pass@host:5432/db")
    assert pg_settings.database_url == "postgresql+asyncpg://user:pass@host:5432/db"

    pg_settings2 = Settings(_env_file=None, database_url="postgresql://user:pass@host:5432/db")
    assert pg_settings2.database_url == "postgresql+asyncpg://user:pass@host:5432/db"


async def test_page_routes_and_logo(client: AsyncClient):
    for path, expected_ct in (
        ("/", "text/html"),
        ("/demo", "text/html"),
        ("/setup", "text/html"),
        ("/design/a", "text/html"),
        ("/design/b", "text/html"),
        ("/design/c", "text/html"),
        ("/static/logo-dark.png", "image/png"),
        ("/favicon.ico", "image/png"),
        ("/favicon.png", "image/png"),
        ("/static/logo.png", "image/png"),
    ):
        resp = await client.get(path)
        assert resp.status_code == 200, f"{path} returned {resp.status_code}"
        assert expected_ct in resp.headers.get("content-type", "")


async def test_store_setup_and_reset_demo(client: AsyncClient):
    # Initial default store is Acme Sneakers
    get_resp = await client.get("/api/store")
    assert get_resp.status_code == 200
    assert get_resp.json()["name"] == "Acme Sneakers"

    # Launch custom Nordic Audio store
    setup_resp = await client.post(
        "/api/store/setup",
        json={
            "name": "Nordic Audio",
            "industry": "Consumer Electronics",
            "currency": "USD",
            "welcome_message": "Ask about headphones and warranty.",
            "preset": "custom",
            "products": [
                {
                    "sku": "NA-HP-101",
                    "name": "Fjord Studio ANC",
                    "category": "Headphones",
                    "description": "Wireless ANC headphones",
                    "price": "299.00",
                    "stock_quantity": 7,
                }
            ],
            "faqs": [
                {
                    "category": "Warranty",
                    "question": "How long is warranty?",
                    "answer": "All headphones include a 2-year warranty.",
                    "keywords": "warranty repair",
                }
            ],
        },
    )
    assert setup_resp.status_code == 200
    setup_data = setup_resp.json()
    assert setup_data["store"]["name"] == "Nordic Audio"
    assert setup_data["products_count"] == 1
    assert "Nordic Audio" in setup_data["env_snippet"]

    # Chat simulator immediately answers with the custom product
    sim_resp = await client.post(
        "/api/chat/simulate",
        json={"message": "How much is Fjord Studio ANC?"},
    )
    assert sim_resp.status_code == 200
    assert "$299.00" in sim_resp.json()["reply"]

    # Reset back to Acme Sneakers demo
    reset_resp = await client.post("/api/store/reset-demo")
    assert reset_resp.status_code == 200
    assert reset_resp.json()["name"] == "Acme Sneakers"
    assert reset_resp.json()["products_count"] == 8
