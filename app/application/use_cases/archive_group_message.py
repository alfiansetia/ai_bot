from app.application.ports import ConversationRepository
from app.domain.models import IncomingQuestion


class ArchiveGroupMessage:
    def __init__(self, conversations: ConversationRepository) -> None:
        self.conversations = conversations

    async def execute(self, question: IncomingQuestion) -> None:
        await self.conversations.save_group_message(question)
