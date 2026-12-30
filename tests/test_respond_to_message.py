"""Test RespondToMessage dengan repository/responder palsu.

Tidak ada akses database, Telegram, atau provider AI: semua port
diganti fake in-memory dari ``tests.fakes``.
"""

import json
import unittest

from app.application.use_cases.respond_to_message import (
    HISTORY_SEARCH_TOOL,
    RespondToMessage,
    requests_current_information,
    resolve_platform_clarification,
)
from app.domain.models import AICompletion
from tests.fakes import (
    FakeAIResponder,
    FakeConversationRepository,
    FakeUserPreferencesRepository,
    make_question,
)

FALLBACK = "Maaf, saya belum bisa menyelesaikan permintaan itu."


def make_use_case(
    *,
    history: list[dict[str, str]] | None = None,
    search_results: list[dict[str, object]] | None = None,
    search_error: Exception | None = None,
    completions: list[AICompletion] | None = None,
    personas: dict[int, str] | None = None,
    context_limit: int = 7,
    context_token_budget: int = 8000,
):
    conversations = FakeConversationRepository(
        history=history,
        search_results=search_results,
        search_error=search_error,
    )
    ai = FakeAIResponder(completions)
    preferences = FakeUserPreferencesRepository(personas)
    use_case = RespondToMessage(
        conversations,
        ai,
        preferences,
        context_limit,
        context_token_budget=context_token_budget,
    )
    return use_case, conversations, ai, preferences


def tool_call(call_id: str, name: str, arguments: object) -> dict[str, object]:
    if not isinstance(arguments, str):
        arguments = json.dumps(arguments)
    return {
        "id": call_id,
        "type": "function",
        "function": {"name": name, "arguments": arguments},
    }


class TestRequestsCurrentInformation(unittest.TestCase):
    def test_terms_that_trigger_web_search(self) -> None:
        for text in (
            "berita terbaru hari ini",
            "Berita teknologi terkini",
            "info apa sekarang?",
            "cari di web tentang gempa",
            "latest news today",
        ):
            with self.subTest(text=text):
                self.assertTrue(requests_current_information(text))

    def test_terms_that_do_not_trigger_web_search(self) -> None:
        for text in ("apa kabar?", "jelaskan fotosintesis", "buatkan puisi"):
            with self.subTest(text=text):
                self.assertFalse(requests_current_information(text))


class TestResolvePlatformClarification(unittest.TestCase):
    HISTORY = [
        {"role": "user", "content": "@aibot info terbaru dari mana?"},
        {
            "role": "assistant",
            "content": "Maksudnya platform yang mana? Sebutkan: telegram atau instagram.",
        },
    ]

    def test_platform_answer_after_clarifying_question(self) -> None:
        result = resolve_platform_clarification(self.HISTORY, "instagram")
        self.assertIsNotNone(result)
        assert result is not None
        self.assertIn("@aibot info terbaru dari mana?", result)
        self.assertIn("platform: instagram", result)

    def test_long_answer_is_not_a_clarification(self) -> None:
        self.assertIsNone(
            resolve_platform_clarification(self.HISTORY, "instagram itu seru sekali ya")
        )

    def test_non_platform_answer_returns_none(self) -> None:
        self.assertIsNone(resolve_platform_clarification(self.HISTORY, "whatsapp"))

    def test_previous_assistant_without_question_returns_none(self) -> None:
        history = [
            {"role": "user", "content": "@aibot sebutkan platform favoritmu"},
            {"role": "assistant", "content": "Platform favorit saya telegram."},
        ]
        self.assertIsNone(resolve_platform_clarification(history, "telegram"))

    def test_previous_user_without_mention_returns_none(self) -> None:
        history = [
            {"role": "user", "content": "info terbaru dari mana?"},
            {
                "role": "assistant",
                "content": "Maksudnya platform yang mana? Telegram atau instagram.",
            },
        ]
        self.assertIsNone(resolve_platform_clarification(history, "telegram"))


class TestRespondToMessage(unittest.IsolatedAsyncioTestCase):
    async def test_old_dropped_messages_are_summarized_and_persisted(self) -> None:
        old_history = [
            {"id": index, "role": "user", "content": f"fakta penting {index}"}
            for index in range(1, 6)
        ]
        conversations = FakeConversationRepository(
            history=[
                *old_history,
                {"id": 6, "role": "assistant", "content": "baik"},
                {"id": 7, "role": "user", "content": "lanjut"},
            ]
        )
        ai = FakeAIResponder(
            [
                AICompletion(text="Ringkasan: fakta penting 1 sampai 5.", tool_calls=[]),
                AICompletion(text="jawaban pertama", tool_calls=[]),
                AICompletion(text="jawaban kedua", tool_calls=[]),
            ]
        )
        use_case = RespondToMessage(
            conversations,
            ai,
            FakeUserPreferencesRepository(),
            context_limit=2,
        )

        await use_case.execute(make_question("pertanyaan pertama"))
        self.assertEqual(
            conversations.summary_saves,
            [(42, "Ringkasan: fakta penting 1 sampai 5.", 5)],
        )

        await use_case.execute(make_question("pertanyaan kedua"))

        response_messages = ai.calls[2]["messages"]
        self.assertEqual(response_messages[0]["role"], "user")  # type: ignore[index]
        self.assertIn(
            "fakta penting 1 sampai 5",
            response_messages[0]["content"],  # type: ignore[index]
        )
        self.assertEqual(len(conversations.summary_saves), 1)

    async def test_summary_failure_does_not_block_normal_answer(self) -> None:
        class FailingSummaryResponder(FakeAIResponder):
            async def complete(
                self,
                messages: list[dict[str, object]],
                tools: list[dict[str, object]],
                persona: str | None = None,
                is_admin: bool = False,
                web_search: bool = False,
            ) -> AICompletion:
                if messages[0].get("role") == "system" and "ringkasan" in str(
                    messages[0].get("content", "")
                ).casefold():
                    raise RuntimeError("summary provider down")
                return await super().complete(messages, tools, persona, is_admin, web_search)

        conversations = FakeConversationRepository(
            history=[
                {"id": index, "role": "user", "content": f"pesan lama {index}"}
                for index in range(1, 7)
            ]
        )
        ai = FailingSummaryResponder(
            [AICompletion(text="jawaban tetap jalan", tool_calls=[])]
        )
        use_case = RespondToMessage(
            conversations,
            ai,
            FakeUserPreferencesRepository(),
            context_limit=1,
        )

        answer = await use_case.execute(make_question("pertanyaan baru"))

        self.assertEqual(answer.text, "jawaban tetap jalan")
        self.assertEqual(conversations.summary_saves, [])

    async def test_simple_answer_uses_history_limit_and_saves_reply(self) -> None:
        use_case, conversations, ai, _ = make_use_case(
            history=[
                {"role": "user", "content": "halo sebelumnya"},
                {"role": "assistant", "content": "halo juga"},
            ],
            completions=[AICompletion(text="ini jawabannya", tool_calls=[])],
            context_limit=7,
        )
        question = make_question("apa kabar?")

        answer = await use_case.execute(question)

        self.assertEqual(answer.conversation_id, 42)
        self.assertEqual(answer.text, "ini jawabannya")
        self.assertEqual(conversations.context_calls, [(question, 100)])
        self.assertEqual(conversations.saved_assistant, [(42, "ini jawabannya")])
        self.assertEqual(len(ai.calls), 1)
        self.assertEqual(
            ai.calls[0]["messages"],
            [
                {"role": "user", "content": "halo sebelumnya"},
                {"role": "assistant", "content": "halo juga"},
                {"role": "user", "content": "apa kabar?"},
            ],
        )
        self.assertEqual(ai.calls[0]["tools"], [])
        self.assertIsNone(ai.calls[0]["persona"])
        self.assertFalse(ai.calls[0]["is_admin"])
        self.assertFalse(ai.calls[0]["web_search"])

    async def test_non_admin_does_not_receive_persona(self) -> None:
        use_case, _, ai, preferences = make_use_case(personas={111: "sabar"})
        await use_case.execute(make_question("halo", is_admin=False))
        self.assertEqual(preferences.get_calls, [])
        self.assertIsNone(ai.calls[0]["persona"])
        self.assertFalse(ai.calls[0]["is_admin"])

    async def test_admin_receives_persona(self) -> None:
        use_case, _, ai, preferences = make_use_case(personas={111: "sabar dan singkat"})
        await use_case.execute(make_question("halo", is_admin=True))
        self.assertEqual(preferences.get_calls, [111])
        self.assertEqual(ai.calls[0]["persona"], "sabar dan singkat")
        self.assertTrue(ai.calls[0]["is_admin"])

    async def test_history_tool_offered_only_when_allowed(self) -> None:
        use_case, _, ai, _ = make_use_case()
        await use_case.execute(
            make_question("jelaskan fotosintesis", allow_history_search=True, is_admin=True)
        )
        self.assertEqual(ai.calls[0]["tools"], [HISTORY_SEARCH_TOOL])

        use_case, _, ai, _ = make_use_case()
        await use_case.execute(
            make_question("jelaskan fotosintesis", allow_history_search=False)
        )
        self.assertEqual(ai.calls[0]["tools"], [])

    async def test_current_information_triggers_web_search_without_tools(self) -> None:
        use_case, conversations, ai, _ = make_use_case()
        await use_case.execute(
            make_question(
                "berita terbaru hari ini",
                allow_history_search=True,
                is_admin=True,
            )
        )
        self.assertTrue(ai.calls[0]["web_search"])
        self.assertEqual(ai.calls[0]["tools"], [])
        self.assertEqual(conversations.search_calls, [])

    async def test_force_web_search_triggers_web_search(self) -> None:
        use_case, _, ai, _ = make_use_case()
        await use_case.execute(make_question("prediksi skor", force_web_search=True))
        self.assertTrue(ai.calls[0]["web_search"])
        self.assertEqual(ai.calls[0]["tools"], [])

    async def test_platform_clarification_rewrites_last_message(self) -> None:
        use_case, _, ai, _ = make_use_case(
            history=[
                {"role": "user", "content": "@aibot info terbaru dari mana?"},
                {
                    "role": "assistant",
                    "content": "Maksudnya platform yang mana? Telegram atau instagram?",
                },
            ]
        )
        await use_case.execute(
            make_question("telegram", allow_history_search=True, is_admin=True)
        )
        last_message = ai.calls[0]["messages"][-1]
        self.assertEqual(last_message["role"], "user")
        self.assertIn("User mengklarifikasi platform: telegram", last_message["content"])
        self.assertTrue(ai.calls[0]["web_search"])
        self.assertEqual(ai.calls[0]["tools"], [])

    async def test_private_follow_up_auto_searches_history(self) -> None:
        question_text = "apa yang tadi kita bahas?"
        use_case, conversations, ai, _ = make_use_case(
            history=[{"role": "user", "content": "halo"}],
            search_results=[
                {"text": "kita bahas makan siang"},
                {"text": question_text},  # salinan pesan saat ini, harus difilter
            ],
        )
        await use_case.execute(
            make_question(question_text, chat_id=111, allow_history_search=True)
        )

        self.assertEqual(len(conversations.search_calls), 1)
        self.assertEqual(
            conversations.search_calls[0],
            {
                "chat_id": 111,
                "current_user_id": 111,
                "days_back": 90,
                "participant_names": [],
                "search_query": question_text,
                "limit": 20,
            },
        )
        messages = ai.calls[0]["messages"]
        # Pesan sistem hasil pencarian disisipkan sebelum pesan user terakhir.
        self.assertEqual(messages[-2]["role"], "system")
        self.assertIn("kita bahas makan siang", messages[-2]["content"])
        self.assertEqual(messages[-1], {"role": "user", "content": question_text})

    async def test_group_follow_up_does_not_auto_search(self) -> None:
        use_case, conversations, _, _ = make_use_case(
            search_results=[{"text": "pesan lama"}]
        )
        await use_case.execute(
            make_question(
                "apa yang tadi dibahas?",
                chat_id=-100123,
                allow_history_search=True,
                is_admin=True,
            )
        )
        self.assertEqual(conversations.search_calls, [])

    async def test_history_search_failure_does_not_break_answer(self) -> None:
        use_case, conversations, ai, _ = make_use_case(
            search_error=RuntimeError("repository sibuk")
        )
        answer = await use_case.execute(
            make_question("apa yang tadi dibahas?", allow_history_search=True)
        )
        self.assertEqual(len(conversations.search_calls), 1)
        self.assertEqual(answer.text, "jawaban default")
        roles = [message["role"] for message in ai.calls[0]["messages"]]
        self.assertNotIn("system", roles)

    async def test_history_tool_call_is_executed_and_clamped(self) -> None:
        long_query = "x" * 300
        names = [f"nama{i}" for i in range(15)]
        use_case, conversations, ai, _ = make_use_case(
            search_results=[{"text": "pesan lama"}],
            completions=[
                AICompletion(
                    text=None,
                    tool_calls=[
                        tool_call(
                            "call_1",
                            "search_chat_history",
                            {
                                "days_back": 999,
                                "participant_names": names,
                                "search_query": long_query,
                            },
                        )
                    ],
                ),
                AICompletion(text="hasil rekap", tool_calls=[]),
            ],
        )
        answer = await use_case.execute(
            make_question("rekap dong", chat_id=-100123, allow_history_search=True, is_admin=True)
        )

        self.assertEqual(answer.text, "hasil rekap")
        self.assertEqual(conversations.saved_assistant, [(42, "hasil rekap")])
        self.assertEqual(len(ai.calls), 2)
        self.assertEqual(len(conversations.search_calls), 1)
        call = conversations.search_calls[0]
        self.assertEqual(call["days_back"], 90)  # dijepit ke maksimum 90
        self.assertEqual(call["participant_names"], names[:10])
        self.assertEqual(call["search_query"], "x" * 255)
        self.assertEqual(call["limit"], 100)
        self.assertEqual(call["chat_id"], -100123)

        second_messages = ai.calls[1]["messages"]
        tool_message = second_messages[-1]
        self.assertEqual(tool_message["role"], "tool")
        self.assertEqual(tool_message["tool_call_id"], "call_1")
        self.assertEqual(
            json.loads(tool_message["content"]),
            {"messages": [{"text": "pesan lama"}], "count": 1},
        )

    async def test_unknown_tool_is_rejected_without_search(self) -> None:
        use_case, conversations, ai, _ = make_use_case(
            completions=[
                AICompletion(
                    text=None,
                    tool_calls=[tool_call("call_9", "delete_everything", {})],
                ),
                AICompletion(text="baik", tool_calls=[]),
            ]
        )
        answer = await use_case.execute(make_question("rekap dong", is_admin=True))

        self.assertEqual(answer.text, "baik")
        self.assertEqual(conversations.search_calls, [])
        tool_message = ai.calls[1]["messages"][-1]
        self.assertEqual(tool_message["tool_call_id"], "call_9")
        self.assertEqual(
            json.loads(tool_message["content"]), {"error": "Tool tidak diizinkan."}
        )

    async def test_invalid_tool_arguments_return_error_result(self) -> None:
        for arguments in ("bukan-json", {"days_back": "abc"}):
            with self.subTest(arguments=arguments):
                use_case, conversations, ai, _ = make_use_case(
                    completions=[
                        AICompletion(
                            text=None,
                            tool_calls=[
                                tool_call("call_1", "search_chat_history", arguments)
                            ],
                        ),
                        AICompletion(text="ok", tool_calls=[]),
                    ]
                )
                await use_case.execute(make_question("rekap dong", is_admin=True))
                self.assertEqual(conversations.search_calls, [])
                tool_message = ai.calls[1]["messages"][-1]
                self.assertEqual(
                    json.loads(tool_message["content"]),
                    {"error": "Argumen pencarian tidak valid."},
                )

    async def test_tool_loop_exhaustion_falls_back(self) -> None:
        completions = [
            AICompletion(
                text=None,
                tool_calls=[tool_call(f"call_{i}", "search_chat_history", {})],
            )
            for i in range(4)
        ]
        use_case, conversations, ai, _ = make_use_case(completions=completions)
        answer = await use_case.execute(make_question("rekap dong", is_admin=True))

        self.assertEqual(len(ai.calls), 4)
        self.assertEqual(answer.text, FALLBACK)
        self.assertEqual(conversations.saved_assistant, [(42, FALLBACK)])

    async def test_empty_completion_falls_back(self) -> None:
        for text in (None, ""):
            with self.subTest(text=text):
                use_case, conversations, _, _ = make_use_case(
                    completions=[AICompletion(text=text, tool_calls=[])]
                )
                answer = await use_case.execute(make_question("halo"))
                self.assertEqual(answer.text, FALLBACK)
                self.assertEqual(conversations.saved_assistant, [(42, FALLBACK)])

    async def test_history_is_trimmed_to_token_budget(self) -> None:
        # Tiap pesan 80 karakter ≈ 20 token; budget 30 hanya menyisakan pesan terakhir.
        use_case, _, ai, _ = make_use_case(
            history=[
                {"role": "user", "content": "a" * 80},
                {"role": "assistant", "content": "b" * 80},
                {"role": "user", "content": "c" * 80},
            ],
            context_token_budget=30,
        )

        await use_case.execute(make_question("halo"))

        self.assertEqual(
            ai.calls[0]["messages"],
            [
                {"role": "user", "content": "c" * 80},
                {"role": "user", "content": "halo"},
            ],
        )

    async def test_history_within_token_budget_is_unchanged(self) -> None:
        history = [
            {"role": "user", "content": "halo"},
            {"role": "assistant", "content": "halo juga"},
        ]
        use_case, _, ai, _ = make_use_case(
            history=history, context_token_budget=1000
        )

        await use_case.execute(make_question("lanjutkan"))

        self.assertEqual(ai.calls[0]["messages"][:2], history)

    def test_non_positive_token_budget_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "CONTEXT_TOKEN_BUDGET"):
            make_use_case(context_token_budget=0)

    async def test_request_and_response_logged_without_content(self) -> None:
        use_case, _, _, _ = make_use_case(
            completions=[AICompletion(text="jawaban rahasia", tool_calls=[])]
        )

        with self.assertLogs(
            "app.application.use_cases.respond_to_message", level="INFO"
        ) as logs:
            await use_case.execute(make_question("pertanyaan rahasia xyz"))

        joined = "\n".join(logs.output)
        self.assertIn("ai_request", joined)
        self.assertIn("ai_response", joined)
        self.assertIn("duration_ms=", joined)
        self.assertIn("tool_calls=0", joined)
        self.assertNotIn("pertanyaan rahasia xyz", joined)
        self.assertNotIn("jawaban rahasia", joined)

    async def test_long_answer_is_truncated_to_4000_chars(self) -> None:
        use_case, conversations, _, _ = make_use_case(
            completions=[AICompletion(text="a" * 5000, tool_calls=[])]
        )
        answer = await use_case.execute(make_question("halo"))
        self.assertEqual(answer.text, "a" * 4000)
        self.assertEqual(conversations.saved_assistant, [(42, "a" * 4000)])


if __name__ == "__main__":
    unittest.main()
