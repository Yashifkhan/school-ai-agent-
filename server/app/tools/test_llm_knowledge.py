import unittest
from unittest.mock import Mock, patch

from app.tools.llm_knowledge import answer_general_question


class EduPilotIdentityPromptTests(unittest.TestCase):
    def test_general_knowledge_prompt_includes_agent_and_founder_identity(self):
        model = Mock()
        model.invoke.return_value = Mock(
            content="EduPilot was founded by Yashif Khan, a GenAI Engineer.",
        )

        with patch("app.tools.llm_knowledge.get_chat_model", return_value=model):
            answer = answer_general_question("Who founded EduPilot?")

        system_prompt = model.invoke.call_args.args[0][0][1]
        self.assertIn("You are EduPilot", system_prompt)
        self.assertIn("founded by Yashif Khan, a GenAI Engineer", system_prompt)
        self.assertEqual(
            answer,
            "EduPilot was founded by Yashif Khan, a GenAI Engineer.",
        )

    def test_general_answer_passes_runtime_callbacks_to_model(self):
        config = {"callbacks": [Mock()]}
        model = Mock()
        model.invoke.return_value = Mock(content="A general answer.")

        with patch("app.tools.llm_knowledge.get_chat_model", return_value=model):
            answer = answer_general_question("What is a school?", config=config)

        self.assertEqual(answer, "A general answer.")
        self.assertIs(model.invoke.call_args.kwargs["config"], config)


if __name__ == "__main__":
    unittest.main()
