from collections.abc import AsyncGenerator

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.api.deps import get_support_engine
from app.db.models import Base, FAQItem, Product
from app.db.seed import seed_database
from app.db.session import get_db
from app.main import create_app
from app.schemas.support import IntentResult, IntentType
from app.services.llm import DeterministicMockProvider, LLMProvider, LLMServiceError
from app.services.notifier import ManagerNotifier
from app.services.support_engine import SupportEngine


class ScriptedLLMProvider(LLMProvider):
    """Configurable test double simulating accurate, hallucinating, or failing LLMs."""

    name = "scripted"

    def __init__(
        self,
        intent: IntentType = IntentType.PRODUCT_INQUIRY,
        confidence: float = 0.92,
        reply: str = "",
        raise_on_classify: bool = False,
        raise_on_reply: bool = False,
    ) -> None:
        self._intent = intent
        self._confidence = confidence
        self._reply = reply
        self._raise_on_classify = raise_on_classify
        self._raise_on_reply = raise_on_reply

    async def classify_intent(
        self, message: str, history: list[dict[str, str]]
    ) -> IntentResult:
        if self._raise_on_classify:
            raise LLMServiceError("Simulated classify outage")
        return IntentResult(intent=self._intent, confidence=self._confidence)

    async def generate_grounded_reply(
        self,
        message: str,
        intent: IntentType,
        products: list[Product],
        faqs: list[FAQItem],
        history: list[dict[str, str]],
    ) -> str:
        if self._raise_on_reply:
            raise LLMServiceError("Simulated generation outage")
        return self._reply


class FakeNotifier(ManagerNotifier):
    def __init__(self) -> None:
        super().__init__(bot_token="", manager_chat_id="")
        self.calls: list[dict] = []

    async def notify_escalation(
        self,
        escalation_id: int,
        customer_name: str,
        channel: str,
        reason: str,
        trigger_message: str,
        priority: str = "normal",
    ) -> bool:
        self.calls.append(
            {
                "escalation_id": escalation_id,
                "customer_name": customer_name,
                "channel": channel,
                "reason": reason,
                "trigger_message": trigger_message,
                "priority": priority,
            }
        )
        return True


@pytest.fixture
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as session:
        await seed_database(session, include_demo_conversations=True)
        yield session

    await engine.dispose()


@pytest.fixture
async def client(db_session: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    app = create_app()

    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
        yield db_session

    async def override_get_engine() -> SupportEngine:
        return SupportEngine(
            session=db_session,
            llm_provider=DeterministicMockProvider(),
            notifier=FakeNotifier(),
            store_name="Acme Sneakers",
        )

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_support_engine] = override_get_engine

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
