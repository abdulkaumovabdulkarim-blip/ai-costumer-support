import re

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import FAQItem, Product
from app.schemas.faq import FAQCreate, FAQUpdate
from app.schemas.product import ProductCreate, ProductUpdate

STOP_WORDS = {
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "do", "does", "did",
    "have", "has", "had", "can", "could", "will", "would", "should", "may", "might",
    "in", "on", "at", "to", "for", "of", "with", "from", "by", "about", "into", "over",
    "and", "or", "but", "not", "if", "then", "than", "so", "as", "it", "its", "this",
    "that", "these", "those", "my", "your", "our", "me", "you", "we", "they", "i",
    "what", "which", "who", "how", "much", "many", "when", "where", "why", "any",
    "some", "there", "here", "hi", "hello", "hey", "please", "thanks", "thank", "tell",
    "show", "give", "want", "need", "know", "price", "cost", "stock", "available",
    "buy", "order", "item", "product", "shoe", "shoes", "sneaker", "sneakers", "pair",
    "right", "now", "still", "left", "long", "take", "does", "policy", "store", "shop",
    # Russian common stop words
    "и", "в", "на", "с", "по", "о", "у", "к", "от", "за", "из", "не", "что", "как",
    "где", "сколько", "есть", "ли", "или", "а", "но", "это", "этот", "эта", "эти",
    "мой", "твой", "наш", "мне", "вам", "для", "про", "привет", "здравствуйте",
    "пожалуйста", "спасибо", "подскажите", "расскажите", "стоит", "цена", "наличие",
}

BROAD_CATALOG_PHRASES = (
    "what do you sell",
    "show catalog",
    "browse catalog",
    "all products",
    "list products",
    "what products",
    "show me products",
    "show sneakers",
    "what shoes",
    "каталог",
    "все товары",
    "что продаете",
)


def tokenize_query(text: str, extra_keywords: list[str] | None = None) -> list[str]:
    """Extract normalized search tokens (len >= 2) filtering out stop words."""
    combined = text
    if extra_keywords:
        combined = f"{text} {' '.join(extra_keywords)}"
    raw_tokens = re.findall(r"[a-zA-Zа-яА-ЯёЁ0-9-]+", combined.lower())
    seen: set[str] = set()
    result: list[str] = []
    for tok in raw_tokens:
        clean = tok.strip("-")
        if len(clean) < 2 or clean in STOP_WORDS:
            continue
        if clean not in seen:
            seen.add(clean)
            result.append(clean)
    return result


def is_broad_catalog_query(text: str) -> bool:
    lowered = text.lower().strip()
    return any(phrase in lowered for phrase in BROAD_CATALOG_PHRASES)


def _score_text_match(token: str, field_text: str, weight: int) -> int:
    if not field_text:
        return 0
    lowered = field_text.lower()
    if re.search(rf"\b{re.escape(token)}\b", lowered):
        return weight * 2
    if token in lowered:
        return weight
    return 0


class CatalogRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    # --- Products ---
    async def list_products(
        self,
        search: str | None = None,
        category: str | None = None,
        stock_status: str | None = None,
        active_only: bool = False,
    ) -> list[Product]:
        stmt = select(Product)
        if active_only:
            stmt = stmt.where(Product.is_active.is_(True))
        if category:
            stmt = stmt.where(Product.category.ilike(category.strip()))
        if search:
            term = f"%{search.strip()}%"
            stmt = stmt.where(
                or_(
                    Product.name.ilike(term),
                    Product.sku.ilike(term),
                    Product.category.ilike(term),
                    Product.description.ilike(term),
                )
            )
        if stock_status == "in_stock":
            stmt = stmt.where(Product.stock_quantity > 5)
        elif stock_status == "low_stock":
            stmt = stmt.where(Product.stock_quantity > 0, Product.stock_quantity <= 5)
        elif stock_status == "out_of_stock":
            stmt = stmt.where(Product.stock_quantity == 0)

        stmt = stmt.order_by(Product.category.asc(), Product.name.asc())
        result = await self.session.scalars(stmt)
        return list(result.all())

    async def get_product(self, product_id: int) -> Product | None:
        return await self.session.get(Product, product_id)

    async def get_product_by_sku(self, sku: str) -> Product | None:
        return await self.session.scalar(select(Product).where(Product.sku == sku.strip()))

    async def get_products_by_ids(self, product_ids: list[int]) -> list[Product]:
        if not product_ids:
            return []
        result = await self.session.scalars(select(Product).where(Product.id.in_(product_ids)))
        return list(result.all())

    async def create_product(self, payload: ProductCreate) -> Product:
        product = Product(**payload.model_dump())
        self.session.add(product)
        await self.session.flush()
        await self.session.refresh(product)
        return product

    async def update_product(self, product: Product, payload: ProductUpdate) -> Product:
        updates = payload.model_dump(exclude_unset=True)
        for field, value in updates.items():
            setattr(product, field, value)
        await self.session.flush()
        await self.session.refresh(product)
        return product

    async def delete_product(self, product: Product) -> None:
        await self.session.delete(product)
        await self.session.flush()

    async def search_products(
        self,
        query: str,
        extra_keywords: list[str] | None = None,
        limit: int = 4,
    ) -> list[Product]:
        active = await self.list_products(active_only=True)
        if not active:
            return []

        if is_broad_catalog_query(query):
            return active[: max(limit, 6)]

        tokens = tokenize_query(query, extra_keywords)
        if not tokens:
            return []

        scored: list[tuple[int, Product]] = []
        for product in active:
            score = 0
            for tok in tokens:
                score += _score_text_match(tok, product.sku, 6)
                score += _score_text_match(tok, product.name, 5)
                score += _score_text_match(tok, product.category, 3)
                score += _score_text_match(tok, product.description, 1)
            if score >= 3:
                scored.append((score, product))

        scored.sort(key=lambda item: (-item[0], item[1].name))
        return [item[1] for item in scored[:limit]]

    # --- FAQ ---
    async def list_faqs(
        self,
        search: str | None = None,
        category: str | None = None,
        active_only: bool = False,
    ) -> list[FAQItem]:
        stmt = select(FAQItem)
        if active_only:
            stmt = stmt.where(FAQItem.is_active.is_(True))
        if category:
            stmt = stmt.where(FAQItem.category.ilike(category.strip()))
        if search:
            term = f"%{search.strip()}%"
            stmt = stmt.where(
                or_(
                    FAQItem.question.ilike(term),
                    FAQItem.answer.ilike(term),
                    FAQItem.keywords.ilike(term),
                    FAQItem.category.ilike(term),
                )
            )
        stmt = stmt.order_by(FAQItem.category.asc(), FAQItem.id.asc())
        result = await self.session.scalars(stmt)
        return list(result.all())

    async def get_faq(self, faq_id: int) -> FAQItem | None:
        return await self.session.get(FAQItem, faq_id)

    async def get_faqs_by_ids(self, faq_ids: list[int]) -> list[FAQItem]:
        if not faq_ids:
            return []
        result = await self.session.scalars(select(FAQItem).where(FAQItem.id.in_(faq_ids)))
        return list(result.all())

    async def create_faq(self, payload: FAQCreate) -> FAQItem:
        faq = FAQItem(**payload.model_dump())
        self.session.add(faq)
        await self.session.flush()
        await self.session.refresh(faq)
        return faq

    async def update_faq(self, faq: FAQItem, payload: FAQUpdate) -> FAQItem:
        updates = payload.model_dump(exclude_unset=True)
        for field, value in updates.items():
            setattr(faq, field, value)
        await self.session.flush()
        await self.session.refresh(faq)
        return faq

    async def delete_faq(self, faq: FAQItem) -> None:
        await self.session.delete(faq)
        await self.session.flush()

    async def search_faqs(
        self,
        query: str,
        extra_keywords: list[str] | None = None,
        limit: int = 3,
    ) -> list[FAQItem]:
        active = await self.list_faqs(active_only=True)
        if not active:
            return []

        tokens = tokenize_query(query, extra_keywords)
        # Keep policy cue words even if they were generic
        lowered = query.lower()
        for cue in ("shipping", "delivery", "return", "refund", "exchange", "payment", "warranty", "size", "sizing", "clean", "cancel", "price", "cost", "international"):
            if cue in lowered and cue not in tokens:
                tokens.append(cue)

        if not tokens:
            return []

        scored: list[tuple[int, FAQItem]] = []
        for faq in active:
            score = 0
            for tok in tokens:
                score += _score_text_match(tok, faq.keywords, 5)
                score += _score_text_match(tok, faq.category, 4)
                score += _score_text_match(tok, faq.question, 4)
                score += _score_text_match(tok, faq.answer, 1)
            if score >= 3:
                scored.append((score, faq))

        scored.sort(key=lambda item: (-item[0], item[1].id))
        return [item[1] for item in scored[:limit]]
