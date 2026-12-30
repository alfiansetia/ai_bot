"""Test authorization for /deletedata without dispatching a real Telegram update."""

import importlib.util
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock

HAS_AIOGRAM = importlib.util.find_spec("aiogram") is not None

if HAS_AIOGRAM:
    from aiogram import Router

    from app.presentation.telegram.misc_commands import register_misc_commands
else:  # pragma: no cover - only needed for dependency-free skip
    Router = None  # type: ignore[assignment,misc]
    register_misc_commands = None  # type: ignore[assignment]


@unittest.skipUnless(HAS_AIOGRAM, "aiogram belum terinstal")
class TestDeleteDataCommand(unittest.IsolatedAsyncioTestCase):
    async def test_non_admin_cannot_delete_data(self) -> None:
        context = SimpleNamespace(
            admin_ids={999},
            allowed_here=AsyncMock(return_value=True),
            delete_user_data=SimpleNamespace(execute=AsyncMock()),
        )
        router = Router()
        register_misc_commands(router, context)
        delete_handler = router.message.handlers[1].callback
        message = SimpleNamespace(
            from_user=SimpleNamespace(id=222),
            reply=AsyncMock(),
        )

        await delete_handler(message, SimpleNamespace())

        context.allowed_here.assert_not_awaited()
        context.delete_user_data.execute.assert_not_awaited()
        message.reply.assert_awaited_once()
        self.assertIn("hanya untuk admin bot", message.reply.await_args.args[0])


if __name__ == "__main__":
    unittest.main()
