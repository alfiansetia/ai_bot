"""Susun teks pengingat yang jatuh tempo lewat AI sesuai persona pemilik.

Bukan template alarm: model menulis satu pesan singkat dan natural dari
isi pengingat + jadwal + pola, dengan persona pemilik diteruskan lewat
port AIResponder (adapter yang menyisipkan preferensi gaya). Kegagalan
AI/DB dibiarkan naik ke pemanggil (server loop) yang memakai template
statis sebagai cadangan.
"""

from app.application.ports import AIResponder, UserPreferencesRepository
from app.application.use_cases.manage_reminders import ManageReminders
from app.domain.models import Reminder

MAX_MESSAGE_LENGTH = 500


class ComposeReminderMessage:
    def __init__(
        self,
        ai_responder: AIResponder,
        preferences: UserPreferencesRepository,
        manage_reminders: ManageReminders,
        reminder_prompt: str,
    ) -> None:
        self.ai_responder = ai_responder
        self.preferences = preferences
        self.manage_reminders = manage_reminders
        self.reminder_prompt = reminder_prompt

    async def execute(self, reminder: Reminder) -> str:
        persona = await self.preferences.get_persona(reminder.owner_user_id)
        recurrence_label = (
            self.manage_reminders.format_recurrence(reminder) or "sekali ini saja"
        )
        user_content = (
            f"Isi pengingat: {reminder.title}\n"
            f"Jadwal kemunculan ini: {self.manage_reminders.format_due(reminder)}\n"
            f"Pola pengulangan: {recurrence_label}\n"
            "Buat satu pesan pengingat singkat dan natural untuk pemiliknya sekarang."
        )
        completion = await self.ai_responder.complete(
            [
                {"role": "system", "content": self.reminder_prompt},
                {"role": "user", "content": user_content},
            ],
            [],
            persona=persona,
            is_admin=False,
            web_search=False,
        )
        text = (completion.text or "").strip()
        if not text:
            raise ValueError("AI tidak menghasilkan pesan pengingat.")
        return text[:MAX_MESSAGE_LENGTH]
