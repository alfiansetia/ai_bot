"""Test ManageUserPersona dengan repository palsu (tanpa database)."""

import unittest

from app.application.use_cases.manage_user_persona import ManageUserPersona
from tests.fakes import FakeUserPreferencesRepository


class TestManageUserPersona(unittest.IsolatedAsyncioTestCase):
    async def test_get_delegates_to_repository(self) -> None:
        preferences = FakeUserPreferencesRepository({7: "sabar"})
        use_case = ManageUserPersona(preferences)
        self.assertEqual(await use_case.get(7), "sabar")
        self.assertIsNone(await use_case.get(999))

    async def test_set_strips_and_saves_persona(self) -> None:
        preferences = FakeUserPreferencesRepository()
        use_case = ManageUserPersona(preferences)
        saved = await use_case.set(7, "  jawab dengan singkat  ")
        self.assertEqual(saved, "jawab dengan singkat")
        self.assertEqual(preferences.set_calls, [(7, "jawab dengan singkat")])

    async def test_set_none_resets_persona(self) -> None:
        preferences = FakeUserPreferencesRepository({7: "sabar"})
        use_case = ManageUserPersona(preferences)
        self.assertIsNone(await use_case.set(7, None))
        self.assertEqual(preferences.set_calls, [(7, None)])
        self.assertNotIn(7, preferences.personas)

    async def test_set_empty_persona_is_rejected(self) -> None:
        preferences = FakeUserPreferencesRepository()
        use_case = ManageUserPersona(preferences)
        with self.assertRaisesRegex(ValueError, "tidak boleh kosong"):
            await use_case.set(7, "   ")
        self.assertEqual(preferences.set_calls, [])

    async def test_set_overlong_persona_is_rejected(self) -> None:
        preferences = FakeUserPreferencesRepository()
        use_case = ManageUserPersona(preferences)
        with self.assertRaisesRegex(ValueError, "maksimal 500 karakter"):
            await use_case.set(7, "a" * 501)
        self.assertEqual(preferences.set_calls, [])

    async def test_set_exactly_500_chars_is_allowed(self) -> None:
        preferences = FakeUserPreferencesRepository()
        use_case = ManageUserPersona(preferences)
        persona = "a" * 500
        self.assertEqual(await use_case.set(7, persona), persona)


if __name__ == "__main__":
    unittest.main()
