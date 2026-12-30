from app.application.ports import ConversationRepository


class CleanupExpiredData:
    def __init__(self, conversations: ConversationRepository) -> None:
        self.conversations = conversations

    async def execute(self, retention_days: int) -> dict[str, int]:
        if retention_days < 1:
            raise ValueError("Retensi data minimal 1 hari.")
        return await self.conversations.delete_messages_older_than(retention_days)
