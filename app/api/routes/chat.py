from fastapi import APIRouter, Depends

from app.api.deps import get_support_engine
from app.schemas.support import SimulateChatRequest, SupportReply
from app.services.support_engine import SupportEngine

router = APIRouter(prefix="/api/chat", tags=["AI Chat Simulator"])


@router.post("/simulate", response_model=SupportReply)
async def simulate_chat(
    payload: SimulateChatRequest,
    engine: SupportEngine = Depends(get_support_engine),
) -> SupportReply:
    return await engine.handle_message(
        external_user_id=payload.external_user_id,
        full_name=payload.customer_name,
        text=payload.message,
        channel="web_simulator",
        username="reviewer",
        conversation_id=payload.conversation_id,
    )
