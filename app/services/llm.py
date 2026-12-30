import json
import logging
import re
from abc import ABC, abstractmethod
from decimal import Decimal

import httpx

from app.config import Settings
from app.db.models import FAQItem, Product
from app.schemas.support import IntentResult, IntentType
from app.services.guardrails import GuardrailsValidator

logger = logging.getLogger(__name__)


class LLMServiceError(Exception):
    """Raised when an external LLM API call fails or returns an invalid payload."""


def _extract_json_object(raw_text: str) -> dict:
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", cleaned, re.DOTALL)
        if not match:
            raise LLMServiceError(f"Could not parse JSON from LLM output: {raw_text[:200]}") from None
        try:
            return json.loads(match.group(0))
        except json.JSONDecodeError as exc:
            raise LLMServiceError(f"Malformed JSON in LLM output: {exc}") from exc


def _build_facts_context(products: list[Product], faqs: list[FAQItem]) -> str:
    sections: list[str] = []
    if products:
        prod_lines = []
        for p in products:
            prod_lines.append(
                f"- Product: {p.name} | SKU: {p.sku} | Category: {p.category} | "
                f"Price: {Decimal(p.price):.2f} {p.currency} | Stock: {p.stock_quantity} | "
                f"Sizes: {p.sizes or 'N/A'} | Description: {p.description}"
            )
        sections.append("VERIFIED PRODUCT DATABASE RECORDS:\n" + "\n".join(prod_lines))
    if faqs:
        faq_lines = [f"- Q: {f.question}\n  A: {f.answer}" for f in faqs]
        sections.append("VERIFIED STORE FAQ RECORDS:\n" + "\n".join(faq_lines))
    return "\n\n".join(sections) if sections else "No matching records found."


SYSTEM_CLASSIFY_PROMPT = (
    "You are an intent classifier for an e-commerce customer support bot. "
    "Classify the customer message into exactly one intent: "
    "greeting, product_inquiry, faq_question, order_status, refund_request, human_handoff, unknown. "
    "Return ONLY strict JSON: {\"intent\": \"...\", \"confidence\": 0.0-1.0, \"keywords\": [\"...\"]}."
)

SYSTEM_REPLY_PROMPT = (
    "You are a concise, helpful customer support assistant for an online sneaker store. "
    "STRICT RULE: Use ONLY the verified product and FAQ facts provided in the context. "
    "NEVER invent, estimate, discount, or modify prices, stock quantities, sizes, or policies. "
    "If a product has stock 0, clearly state it is out of stock. "
    "Reply in the same language as the customer message."
)


class LLMProvider(ABC):
    name: str = "base"

    @abstractmethod
    async def classify_intent(
        self, message: str, history: list[dict[str, str]]
    ) -> IntentResult:
        raise NotImplementedError

    @abstractmethod
    async def generate_grounded_reply(
        self,
        message: str,
        intent: IntentType,
        products: list[Product],
        faqs: list[FAQItem],
        history: list[dict[str, str]],
    ) -> str:
        raise NotImplementedError


def classify_with_rules(message: str) -> IntentResult:
    """Deterministic bilingual (EN/RU) rule-based intent classifier for mock mode & fallback."""
    lowered = message.lower().strip()

    human_cues = (
        "human", "manager", "agent", "person", "operator", "support team",
        "talk to someone", "speak to someone", "live chat",
        "менеджер", "оператор", "человек", "позовите", "соедини",
    )
    if any(cue in lowered for cue in human_cues):
        return IntentResult(intent=IntentType.HUMAN_HANDOFF, confidence=0.95)

    refund_cues = (
        "refund", "money back", "chargeback", "return my order", "defective",
        "возврат", "верните деньги", "брак",
    )
    if any(cue in lowered for cue in refund_cues):
        # Policy question vs active refund request
        if "what is" in lowered or "how do" in lowered or "policy" in lowered:
            if "i need a refund" in lowered or "want a refund" in lowered or "my order" in lowered:
                return IntentResult(intent=IntentType.REFUND_REQUEST, confidence=0.94)
            return IntentResult(intent=IntentType.FAQ_QUESTION, confidence=0.91)
        return IntentResult(intent=IntentType.REFUND_REQUEST, confidence=0.92)

    order_cues = (
        "where is my order", "order status", "track my order", "order #",
        "my order", "tracking number", "cancel my order", "modify my order",
        "статус заказа", "где мой заказ", "трек", "отменить заказ",
    )
    if any(cue in lowered for cue in order_cues):
        return IntentResult(intent=IntentType.ORDER_STATUS, confidence=0.9)

    faq_cues = (
        "shipping", "delivery", "return policy", "exchange", "payment",
        "visa", "paypal", "apple pay", "warranty", "size up", "sizing",
        "how do", "fit", "clean", "wash", "international", "cancel or modify",
        "доставка", "оплата", "гарантия", "размер", "уход", "стирать",
    )
    if any(cue in lowered for cue in faq_cues):
        return IntentResult(intent=IntentType.FAQ_QUESTION, confidence=0.9)

    greeting_cues = ("hi", "hello", "hey", "good morning", "good evening", "привет", "здравствуйте")
    words = re.findall(r"[a-zA-Zа-яА-ЯёЁ]+", lowered)
    if words and len(words) <= 3 and any(w in greeting_cues for w in words):
        return IntentResult(intent=IntentType.GREETING, confidence=0.96)

    product_cues = (
        "how much", "price", "cost", "stock", "available", "left", "buy",
        "catalog", "sell", "size", "sizes", "shoe", "shoes", "sneaker",
        "runner", "trail", "marathon", "socks", "kit", "cloudrunner",
        "aeropace", "trailblazer", "urbanglide", "courtretr", "summitgrip",
        "merino", "shield", "sku", "acme-",
        "сколько", "стоит", "цена", "наличи", "каталог", "купить", "кроссов",
    )
    if any(cue in lowered for cue in product_cues):
        return IntentResult(intent=IntentType.PRODUCT_INQUIRY, confidence=0.89)

    return IntentResult(intent=IntentType.UNKNOWN, confidence=0.55)


class DeterministicMockProvider(LLMProvider):
    """Zero-key provider that classifies intents via rules and builds 100% DB-grounded replies."""

    name = "mock"

    def __init__(self) -> None:
        self._guardrails = GuardrailsValidator()

    async def classify_intent(
        self, message: str, history: list[dict[str, str]]
    ) -> IntentResult:
        return classify_with_rules(message)

    async def generate_grounded_reply(
        self,
        message: str,
        intent: IntentType,
        products: list[Product],
        faqs: list[FAQItem],
        history: list[dict[str, str]],
    ) -> str:
        return self._guardrails.build_deterministic_fallback(products, faqs)


class OpenAICompatibleProvider(LLMProvider):
    """Calls any OpenAI-compatible /chat/completions API (OpenAI, Groq, OpenRouter, vLLM)."""

    name = "openai"

    def __init__(
        self,
        api_key: str,
        base_url: str = "https://api.openai.com/v1",
        model: str = "gpt-4o-mini",
        timeout_seconds: float = 20.0,
    ) -> None:
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout_seconds = timeout_seconds

    async def _chat(self, messages: list[dict[str, str]], temperature: float = 0.2) -> str:
        url = f"{self.base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
        }
        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                response = await client.post(url, headers=headers, json=payload)
                response.raise_for_status()
                data = response.json()
        except httpx.HTTPError as exc:
            raise LLMServiceError(f"LLM API HTTP error: {exc}") from exc
        except Exception as exc:
            raise LLMServiceError(f"Unexpected LLM API error: {exc}") from exc

        try:
            return str(data["choices"][0]["message"]["content"]).strip()
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMServiceError(f"Unexpected LLM response schema: {exc}") from exc

    async def classify_intent(
        self, message: str, history: list[dict[str, str]]
    ) -> IntentResult:
        messages = [
            {"role": "system", "content": SYSTEM_CLASSIFY_PROMPT},
            {"role": "user", "content": message},
        ]
        raw = await self._chat(messages, temperature=0.0)
        parsed = _extract_json_object(raw)
        intent_raw = str(parsed.get("intent", "unknown")).lower()
        try:
            intent = IntentType(intent_raw)
        except ValueError:
            intent = IntentType.UNKNOWN
        confidence = float(parsed.get("confidence", 0.7))
        confidence = max(0.0, min(1.0, confidence))
        keywords = [str(k) for k in parsed.get("keywords", []) if isinstance(k, str)][:8]
        return IntentResult(intent=intent, confidence=confidence, keywords=keywords)

    async def generate_grounded_reply(
        self,
        message: str,
        intent: IntentType,
        products: list[Product],
        faqs: list[FAQItem],
        history: list[dict[str, str]],
    ) -> str:
        facts = _build_facts_context(products, faqs)
        messages = [{"role": "system", "content": SYSTEM_REPLY_PROMPT}]
        for item in history[-4:]:
            role = "assistant" if item.get("role") in ("assistant", "manager") else "user"
            messages.append({"role": role, "content": item.get("content", "")})
        messages.append(
            {
                "role": "user",
                "content": f"{facts}\n\nDetected intent: {intent.value}\nCustomer question: {message}",
            }
        )
        return await self._chat(messages, temperature=0.2)


class GeminiNativeProvider(LLMProvider):
    """Calls Google Gemini REST generateContent endpoint."""

    name = "gemini"

    def __init__(
        self,
        api_key: str,
        model: str = "gemini-2.0-flash",
        timeout_seconds: float = 20.0,
    ) -> None:
        self.api_key = api_key
        self.model = model
        self.timeout_seconds = timeout_seconds

    async def _generate(self, system_prompt: str, user_prompt: str, temperature: float = 0.2) -> str:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
        payload = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {"temperature": temperature},
        }
        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                response = await client.post(
                    url, params={"key": self.api_key}, json=payload
                )
                response.raise_for_status()
                data = response.json()
        except httpx.HTTPError as exc:
            raise LLMServiceError(f"Gemini API HTTP error: {exc}") from exc
        except Exception as exc:
            raise LLMServiceError(f"Unexpected Gemini API error: {exc}") from exc

        try:
            return str(data["candidates"][0]["content"]["parts"][0]["text"]).strip()
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMServiceError(f"Unexpected Gemini response schema: {exc}") from exc

    async def classify_intent(
        self, message: str, history: list[dict[str, str]]
    ) -> IntentResult:
        raw = await self._generate(SYSTEM_CLASSIFY_PROMPT, message, temperature=0.0)
        parsed = _extract_json_object(raw)
        intent_raw = str(parsed.get("intent", "unknown")).lower()
        try:
            intent = IntentType(intent_raw)
        except ValueError:
            intent = IntentType.UNKNOWN
        confidence = max(0.0, min(1.0, float(parsed.get("confidence", 0.7))))
        keywords = [str(k) for k in parsed.get("keywords", []) if isinstance(k, str)][:8]
        return IntentResult(intent=intent, confidence=confidence, keywords=keywords)

    async def generate_grounded_reply(
        self,
        message: str,
        intent: IntentType,
        products: list[Product],
        faqs: list[FAQItem],
        history: list[dict[str, str]],
    ) -> str:
        facts = _build_facts_context(products, faqs)
        prompt = f"{facts}\n\nDetected intent: {intent.value}\nCustomer question: {message}"
        return await self._generate(SYSTEM_REPLY_PROMPT, prompt, temperature=0.2)


def get_llm_provider(settings: Settings) -> LLMProvider:
    effective = settings.effective_llm_provider
    if effective == "openai":
        return OpenAICompatibleProvider(
            api_key=settings.llm_api_key,
            base_url=settings.llm_base_url,
            model=settings.llm_model,
            timeout_seconds=settings.llm_timeout_seconds,
        )
    if effective == "gemini":
        return GeminiNativeProvider(
            api_key=settings.llm_api_key,
            model=settings.llm_model,
            timeout_seconds=settings.llm_timeout_seconds,
        )
    return DeterministicMockProvider()
