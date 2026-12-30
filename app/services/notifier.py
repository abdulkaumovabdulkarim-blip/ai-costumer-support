import logging

import httpx

logger = logging.getLogger(__name__)


class ManagerNotifier:
    """Sends escalation alerts to the configured Telegram manager chat."""

    def __init__(self, bot_token: str = "", manager_chat_id: str = "") -> None:
        self.bot_token = bot_token.strip()
        self.manager_chat_id = manager_chat_id.strip()

    @property
    def is_configured(self) -> bool:
        return bool(self.bot_token and self.manager_chat_id)

    async def notify_escalation(
        self,
        escalation_id: int,
        customer_name: str,
        channel: str,
        reason: str,
        trigger_message: str,
        priority: str = "normal",
    ) -> bool:
        if not self.is_configured:
            logger.info(
                "Escalation #%s logged (Telegram manager notifications not configured).",
                escalation_id,
            )
            return False

        text = (
            f"🚨 New Support Escalation #{escalation_id} [{priority.upper()}]\n"
            f"Customer: {customer_name} ({channel})\n"
            f"Reason: {reason}\n"
            f"Message: {trigger_message}"
        )
        url = f"https://api.telegram.org/bot{self.bot_token}/sendMessage"
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.post(
                    url,
                    json={
                        "chat_id": self.manager_chat_id,
                        "text": text,
                    },
                )
                response.raise_for_status()
            return True
        except Exception as exc:
            logger.warning("Failed to send Telegram alert for escalation #%s: %s", escalation_id, exc)
            return False
