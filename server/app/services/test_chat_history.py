import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from fastapi import HTTPException

from app.main import ChatRequest, RenameConversationRequest, chat
from app.services.chat_service import (
    delete_chat,
    rename_chat,
    save_assistant_message,
    save_user_message,
)


class ChatHistoryTests(unittest.TestCase):
    def test_rename_titles_are_limited_to_ten_words_and_trimmed(self):
        request = RenameConversationRequest(
            branch_id=2,
            title="  School Student Records  ",
        )
        self.assertEqual(request.title, "School Student Records")

        with self.assertRaises(ValueError):
            RenameConversationRequest(
                branch_id=2,
                title="one two three four five six seven eight nine ten eleven",
            )

    def test_rename_chat_is_scoped_to_branch(self):
        db = Mock()
        chat_record = SimpleNamespace(id=12, title="Old")
        db.scalar.return_value = chat_record

        renamed = rename_chat(db, 12, 2, "New title")

        self.assertIs(renamed, chat_record)
        self.assertEqual(chat_record.title, "New title")
        self.assertIn("chats.branch_id = :branch_id_1", str(db.scalar.call_args.args[0]))
        db.commit.assert_called_once()

    def test_delete_removes_all_messages_for_only_the_selected_chat(self):
        db = Mock()
        chat_record = SimpleNamespace(id=12)
        db.scalar.return_value = chat_record

        self.assertTrue(delete_chat(db, 12, 2))

        delete_messages = db.execute.call_args.args[0]
        compiled_delete = delete_messages.compile()
        self.assertIn("DELETE FROM messages", str(compiled_delete))
        self.assertIn("messages.chat_id =", str(compiled_delete))
        self.assertIn(12, compiled_delete.params.values())
        self.assertNotIn("LIMIT", str(compiled_delete).upper())
        self.assertIn("chats.branch_id = :branch_id_1", str(db.scalar.call_args.args[0]))
        db.delete.assert_called_once_with(chat_record)
        db.commit.assert_called_once()

    def test_saves_user_message_with_first_query_title_and_next_sequence(self):
        db = Mock()
        chat_record = SimpleNamespace(id=12, title=None)
        db.scalar.side_effect = [
            chat_record,
            4,
        ]

        save_user_message(db, 12, "First question")

        lock_statement = db.scalar.call_args_list[0].args[0]
        self.assertIn("FOR UPDATE", str(lock_statement))
        message = db.add.call_args.args[0]
        self.assertEqual(
            (message.role, message.content, message.sequence),
            ("user", "First question", 5),
        )
        self.assertEqual(chat_record.title, "First question")
        self.assertEqual(db.commit.call_count, 1)

    def test_saves_assistant_message_at_next_sequence(self):
        db = Mock()
        db.scalar.side_effect = [SimpleNamespace(id=12), 5]

        save_assistant_message(db, 12, "An answer")

        message = db.add.call_args.args[0]
        self.assertEqual(
            (message.role, message.content, message.sequence),
            ("assistant", "An answer", 6),
        )
        self.assertEqual(db.commit.call_count, 1)

    def test_chat_uses_saved_history_and_persists_current_exchange(self):
        request = ChatRequest(
            conversation_id=12,
            branch_id=2,
            conversation_history=[
                {"role": "user", "content": "Untrusted browser history"},
                {"role": "user", "content": "Current question"},
            ],
        )
        chat_record = SimpleNamespace(id=12, title="Saved title")
        saved_messages = [
            SimpleNamespace(role="user", content="Saved question"),
            SimpleNamespace(role="assistant", content="Saved answer"),
        ]
        db = Mock()

        with (
            patch(
                "app.main.get_chat_with_messages",
                return_value=(chat_record, saved_messages),
            ),
            patch(
                "app.main.resolve_ai_selection",
                return_value=("gemini", "gemini-3.8-flash"),
            ),
            patch(
                "app.main.run_agent",
                new_callable=AsyncMock,
                return_value=(
                    "Generated answer",
                    {"input_tokens": 25, "output_tokens": 5, "context_tokens": 30},
                ),
            ) as run_agent,
            patch("app.main.save_user_message") as persist_user,
            patch("app.main.save_assistant_message") as persist_assistant,
        ):
            response = asyncio.run(chat(request, db))

        self.assertEqual(response.answer, "Generated answer")
        self.assertEqual(response.usage.context_tokens, 30)
        self.assertEqual(response.usage.context_limit_tokens, 1_048_576)
        self.assertEqual(
            run_agent.call_args.args[4],
            [
                {"role": "user", "content": "Saved question"},
                {"role": "assistant", "content": "Saved answer"},
            ],
        )
        persist_user.assert_called_once_with(db, 12, "Current question")
        persist_assistant.assert_called_once_with(db, 12, "Generated answer")

    def test_retry_does_not_duplicate_a_saved_pending_user_message(self):
        request = ChatRequest(
            conversation_id=12,
            branch_id=2,
            conversation_history=[{"role": "user", "content": "Pending question"}],
        )
        chat_record = SimpleNamespace(id=12, title="Pending question")
        pending_message = SimpleNamespace(role="user", content="Pending question")

        with (
            patch(
                "app.main.get_chat_with_messages",
                return_value=(chat_record, [pending_message]),
            ),
            patch(
                "app.main.resolve_ai_selection",
                return_value=("gemini", "gemini-3.8-flash"),
            ),
            patch(
                "app.main.run_agent",
                new_callable=AsyncMock,
                return_value=("Generated answer", None),
            ) as run_agent,
            patch("app.main.save_user_message") as persist_user,
            patch("app.main.save_assistant_message"),
        ):
            asyncio.run(chat(request, Mock()))

        self.assertEqual(run_agent.call_args.args[4], [])
        persist_user.assert_not_called()

    def test_chat_rejects_chat_from_another_branch(self):
        request = ChatRequest(
            conversation_id=12,
            branch_id=3,
            conversation_history=[{"role": "user", "content": "Question"}],
        )

        with (
            patch("app.main.get_chat_with_messages", return_value=None),
            patch("app.main.run_agent", new_callable=AsyncMock) as run_agent,
            self.assertRaises(HTTPException) as raised,
        ):
            asyncio.run(chat(request, Mock()))

        self.assertEqual(raised.exception.status_code, 404)
        run_agent.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
