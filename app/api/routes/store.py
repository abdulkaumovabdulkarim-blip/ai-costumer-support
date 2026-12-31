from fastapi import APIRouter, Depends
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import verify_admin_key
from app.db.models import (
    Conversation,
    Customer,
    Escalation,
    FAQItem,
    Message,
    Product,
    StoreProfile,
    utc_now,
)
from app.db.seed import DEFAULT_STORE_PROFILE, PRESET_STORES, seed_database
from app.db.session import get_db
from app.schemas.store import StoreProfileRead, StoreSetupRequest, StoreSetupResponse

router = APIRouter(prefix="/api/store", tags=["Store Setup"])


async def _get_or_create_profile(session: AsyncSession) -> StoreProfile:
    profile = await session.scalar(select(StoreProfile).order_by(StoreProfile.id.asc()).limit(1))
    if profile is None:
        profile = StoreProfile(**DEFAULT_STORE_PROFILE)
        session.add(profile)
        await session.flush()
    return profile


async def _build_profile_read(session: AsyncSession, profile: StoreProfile) -> StoreProfileRead:
    products_count = (await session.scalar(select(func.count(Product.id)))) or 0
    faqs_count = (await session.scalar(select(func.count(FAQItem.id)))) or 0
    return StoreProfileRead(
        id=profile.id,
        name=profile.name,
        industry=profile.industry,
        currency=profile.currency,
        welcome_message=profile.welcome_message,
        updated_at=profile.updated_at,
        products_count=products_count,
        faqs_count=faqs_count,
    )


@router.get("", response_model=StoreProfileRead)
async def get_store_profile(session: AsyncSession = Depends(get_db)) -> StoreProfileRead:
    profile = await _get_or_create_profile(session)
    await session.commit()
    return await _build_profile_read(session, profile)


@router.get("/presets")
async def list_store_presets() -> list[dict]:
    result = []
    for key, preset in PRESET_STORES.items():
        result.append(
            {
                "key": key,
                "name": preset["name"],
                "industry": preset["industry"],
                "currency": preset["currency"],
                "welcome_message": preset["welcome_message"],
                "products": [
                    {
                        "sku": p["sku"],
                        "name": p["name"],
                        "category": p["category"],
                        "description": p["description"],
                        "price": str(p["price"]),
                        "stock_quantity": p["stock_quantity"],
                        "sizes": p.get("sizes"),
                    }
                    for p in preset["products"]
                ],
                "faqs": list(preset["faqs"]),
            }
        )
    return result


@router.post(
    "/setup",
    response_model=StoreSetupResponse,
    dependencies=[Depends(verify_admin_key)],
)
async def setup_custom_store(
    payload: StoreSetupRequest,
    session: AsyncSession = Depends(get_db),
) -> StoreSetupResponse:
    """Replace the active workspace with a user-configured store catalog and FAQ."""
    profile = await _get_or_create_profile(session)
    profile.name = payload.name.strip()
    profile.industry = payload.industry.strip()
    profile.currency = payload.currency.strip().upper()
    profile.welcome_message = payload.welcome_message.strip()
    profile.updated_at = utc_now()

    # Reset workspace data cleanly so the new store starts fresh
    await session.execute(delete(Escalation))
    await session.execute(delete(Message))
    await session.execute(delete(Conversation))
    await session.execute(delete(Customer))
    await session.execute(delete(Product))
    await session.execute(delete(FAQItem))

    products_to_insert = payload.products
    faqs_to_insert = payload.faqs

    # Fall back to preset items when caller selected a preset without overriding rows
    if payload.preset in PRESET_STORES and not products_to_insert:
        preset_data = PRESET_STORES[payload.preset]
        for item in preset_data["products"]:
            session.add(
                Product(
                    sku=item["sku"],
                    name=item["name"],
                    category=item["category"],
                    description=item["description"],
                    price=item["price"],
                    currency=profile.currency,
                    stock_quantity=item["stock_quantity"],
                    sizes=item.get("sizes"),
                    is_active=True,
                )
            )
        products_count = len(preset_data["products"])
    else:
        seen_skus: set[str] = set()
        products_count = 0
        for idx, item in enumerate(products_to_insert, start=1):
            sku = item.sku.strip().upper()
            if sku in seen_skus:
                sku = f"{sku}-{idx}"
            seen_skus.add(sku)
            session.add(
                Product(
                    sku=sku,
                    name=item.name.strip(),
                    category=item.category.strip() or "General",
                    description=item.description.strip(),
                    price=item.price,
                    currency=profile.currency,
                    stock_quantity=item.stock_quantity,
                    sizes=item.sizes.strip() if item.sizes else None,
                    is_active=True,
                )
            )
            products_count += 1

    if payload.preset in PRESET_STORES and not faqs_to_insert:
        preset_faqs = PRESET_STORES[payload.preset]["faqs"]
        for item in preset_faqs:
            session.add(FAQItem(**item, is_active=True))
        faqs_count = len(preset_faqs)
    else:
        faqs_count = 0
        for item in faqs_to_insert:
            session.add(
                FAQItem(
                    category=item.category.strip() or "General",
                    question=item.question.strip(),
                    answer=item.answer.strip(),
                    keywords=item.keywords.strip(),
                    is_active=True,
                )
            )
            faqs_count += 1

    await session.commit()
    await session.refresh(profile)

    env_snippet = (
        f"STORE_NAME=\"{profile.name}\"\n"
        f"DATABASE_URL=postgresql+asyncpg://postgres:postgres@db:5432/support_db\n"
        f"TELEGRAM_BOT_TOKEN=<your_botfather_token>\n"
        f"MANAGER_CHAT_ID=<your_telegram_user_or_group_id>\n"
        f"LLM_PROVIDER=auto\n"
        f"LLM_API_KEY=<optional_openai_or_gemini_key>\n"
        f"LLM_MODEL=gpt-4o-mini"
    )

    return StoreSetupResponse(
        store=await _build_profile_read(session, profile),
        products_count=products_count,
        faqs_count=faqs_count,
        env_snippet=env_snippet,
    )


@router.post(
    "/reset-demo",
    response_model=StoreProfileRead,
    dependencies=[Depends(verify_admin_key)],
)
async def reset_demo_store(session: AsyncSession = Depends(get_db)) -> StoreProfileRead:
    """Restore the default Acme Sneakers demo store with sample conversations."""
    await session.execute(delete(Escalation))
    await session.execute(delete(Message))
    await session.execute(delete(Conversation))
    await session.execute(delete(Customer))
    await session.execute(delete(Product))
    await session.execute(delete(FAQItem))
    await session.execute(delete(StoreProfile))
    await session.flush()

    await seed_database(session, include_demo_conversations=True)
    profile = await _get_or_create_profile(session)
    return await _build_profile_read(session, profile)
