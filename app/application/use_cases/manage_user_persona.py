from app.application.ports import UserPreferencesRepository


class ManageUserPersona:
    MAX_PERSONA_LENGTH = 500

    def __init__(self, preferences: UserPreferencesRepository) -> None:
        self.preferences = preferences

    async def get(self, user_id: int) -> str | None:
        return await self.preferences.get_persona(user_id)

    async def set(self, user_id: int, persona: str | None) -> str | None:
        if persona is None:
            await self.preferences.set_persona(user_id, None)
            return None
        persona = persona.strip()
        if not persona:
            raise ValueError("Persona tidak boleh kosong.")
        if len(persona) > self.MAX_PERSONA_LENGTH:
            raise ValueError(
                f"Persona maksimal {self.MAX_PERSONA_LENGTH} karakter."
            )
        await self.preferences.set_persona(user_id, persona)
        return persona


