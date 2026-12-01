import asyncio
import unittest
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

from app.agent.graph import agent_graph
from app.agent.nodes import classify_query_node
from app.main import app, run_agent


class StudentRosterTests(unittest.TestCase):
    def test_roster_query_uses_school_db_without_classifier_call(self):
        with patch("app.agent.nodes.classify_query") as classify:
            result = classify_query_node({"query": "Show me all students"})

        classify.assert_not_called()
        self.assertEqual(result["classification"].intent, "list_students")
        self.assertEqual(result["classification"].sources, ["school_db"])
        self.assertFalse(result["classification"].needs_clarification)

    def test_named_student_info_query_is_routed_to_profile_search(self):
        result = classify_query_node({
            "query": "get the all info of Aarav sharma",
        })

        self.assertEqual(result["classification"].intent, "student_profile")
        self.assertEqual(
            result["student_search_filters"],
            {"first_name": "Aarav", "last_name": "sharma"},
        )

    def test_student_class_search_is_routed_with_class_filter(self):
        result = classify_query_node({
            "query": "Show all students in class 10th",
        })

        self.assertEqual(result["classification"].intent, "student_search")
        self.assertEqual(
            result["student_search_filters"],
            {"class_name": "10th"},
        )

    def test_student_search_extracts_supported_service_filters(self):
        result = classify_query_node({
            "query": (
                "Find students with first name Aarav, last name Sharma, "
                "age 15, class 10th, email aarav@example.com"
            ),
        })

        self.assertEqual(result["classification"].intent, "student_search")
        self.assertEqual(
            result["student_search_filters"],
            {
                "first_name": "Aarav",
                "last_name": "Sharma",
                "class_name": "10th",
                "age": 15,
                "email": "aarav@example.com",
            },
        )

    def test_student_controller_is_registered_on_served_app(self):
        included_router = next(
            route.original_router
            for route in app.routes
            if hasattr(route, "original_router")
        )
        paths = [route.path for route in included_router.routes]

        self.assertIn("/api/v1/students/", paths)
        self.assertEqual(paths.count("/api/v1/students/query"), 1)

    def test_graph_returns_roster_from_student_service(self):
        db = Mock()
        students = [
            SimpleNamespace(
                student_id=1,
                first_name="Aarav",
                last_name="Sharma",
                age=12,
                class_name="5",
                email="not-for-roster@example.test",
                created_at=None,
            ),
            SimpleNamespace(
                student_id=2,
                first_name="Anaya",
                last_name="Verma",
                age=11,
                class_name="4",
                email="not-for-roster@example.test",
                created_at=None,
            ),
        ]

        async def run_graph():
            return await agent_graph.ainvoke(
                {
                    "query": "Show me all students",
                    "conversation_id": "roster-test",
                    "source_results": [],
                },
                config={"configurable": {"thread_id": str(uuid4())}},
            )

        with (
            patch(
                "app.agent.source_nodes.database_connection.SessionLocal",
                return_value=db,
            ) as session_factory,
            patch(
                "app.agent.source_nodes.get_all_students",
                return_value=students,
            ) as fetch_students,
        ):
            result = asyncio.run(run_graph())

        session_factory.assert_called_once_with()
        fetch_students.assert_called_once_with(db, trace_id="roster-test")
        db.close.assert_called_once_with()
        self.assertEqual(result["classification"].intent, "list_students")
        self.assertTrue(result["final_answer"].startswith("Students (2):"))
        self.assertIn("Student ID: 1", result["final_answer"])
        self.assertIn("First name: Aarav", result["final_answer"])
        self.assertIn("Last name: Sharma", result["final_answer"])
        self.assertIn("Age: 12", result["final_answer"])
        self.assertIn("Class: 5", result["final_answer"])
        self.assertIn("Email: not-for-roster@example.test", result["final_answer"])

    def test_graph_returns_named_student_info_from_search_service(self):
        db = Mock()
        student = SimpleNamespace(
            student_id=7,
            first_name="Aarav",
            last_name="Sharma",
            age=12,
            class_name="7",
            email="aarav@example.test",
            created_at=datetime(2026, 1, 2, 3, 4, 5),
        )

        async def run_graph():
            return await agent_graph.ainvoke(
                {
                    "query": "get the all info of Aarav sharma",
                    "conversation_id": "student-profile-test",
                    "source_results": [],
                },
                config={"configurable": {"thread_id": str(uuid4())}},
            )

        with (
            patch(
                "app.agent.source_nodes.database_connection.SessionLocal",
                return_value=db,
            ),
            patch(
                "app.agent.source_nodes.search_student_records",
                return_value=[student],
            ) as search_students,
        ):
            result = asyncio.run(run_graph())

        search_students.assert_called_once_with(
            db,
            first_name="Aarav",
            last_name="sharma",
            trace_id="student-profile-test",
        )
        db.close.assert_called_once_with()
        self.assertEqual(result["classification"].intent, "student_profile")
        self.assertIn("Aarav Sharma", result["final_answer"])
        self.assertIn("Student ID: 7", result["final_answer"])
        self.assertIn("Age: 12", result["final_answer"])
        self.assertIn("Class: 7", result["final_answer"])
        self.assertIn("Email: aarav@example.test", result["final_answer"])

    def test_graph_searches_students_by_class_using_service(self):
        db = Mock()
        student = SimpleNamespace(
            student_id=10,
            first_name="Anaya",
            last_name="Verma",
            age=15,
            class_name="10th",
            email="anaya@example.test",
            created_at=None,
        )

        async def run_graph():
            return await agent_graph.ainvoke(
                {
                    "query": "Show all students in class 10th",
                    "conversation_id": "student-class-search-test",
                    "source_results": [],
                },
                config={"configurable": {"thread_id": str(uuid4())}},
            )

        with (
            patch(
                "app.agent.source_nodes.database_connection.SessionLocal",
                return_value=db,
            ),
            patch(
                "app.agent.source_nodes.search_student_records",
                return_value=[student],
            ) as search_students,
        ):
            result = asyncio.run(run_graph())

        search_students.assert_called_once_with(
            db,
            class_name="10th",
            trace_id="student-class-search-test",
        )
        db.close.assert_called_once_with()
        self.assertEqual(result["classification"].intent, "student_search")
        self.assertIn("Class: 10th", result["final_answer"])
        self.assertIn("Anaya", result["final_answer"])

    def test_non_roster_database_operations_report_unsupported(self):
        from app.agent.source_nodes import school_db_node

        result = school_db_node({
            "query": "Show Aarav's attendance",
            "source_results": [],
        })

        self.assertEqual(result["source_results"][0]["status"], "error")
        self.assertEqual(
            result["source_results"][0]["message"],
            "This query is not supported by the current student "
            "database integration.",
        )

    def test_graph_reports_database_not_connected(self):
        async def run_graph():
            return await agent_graph.ainvoke(
                {
                    "query": "Show me all students",
                    "source_results": [],
                },
                config={"configurable": {"thread_id": str(uuid4())}},
            )

        with patch(
            "app.agent.source_nodes.database_connection.SessionLocal",
            None,
        ):
            result = asyncio.run(run_graph())

        self.assertEqual(result["source_results"][0]["status"], "error")
        self.assertIn("Student database is not connected", result["final_answer"])

    def test_graph_logs_traceback_when_student_query_fails(self):
        db = Mock()

        async def run_graph():
            return await agent_graph.ainvoke(
                {
                    "query": "Show me all students",
                    "conversation_id": "failed-roster-test",
                    "source_results": [],
                },
                config={"configurable": {"thread_id": str(uuid4())}},
            )

        with (
            patch(
                "app.agent.source_nodes.database_connection.SessionLocal",
                return_value=db,
            ),
            patch(
                "app.agent.source_nodes.get_all_students",
                side_effect=RuntimeError("query failed"),
            ),
            self.assertLogs("app.agent.source_nodes", level="ERROR") as logs,
        ):
            result = asyncio.run(run_graph())

        db.close.assert_called_once_with()
        self.assertEqual(result["source_results"][0]["status"], "error")
        self.assertIn("Traceback (most recent call last)", "\n".join(logs.output))
        self.assertIn("failed-roster-test", "\n".join(logs.output))

    def test_chat_agent_does_not_pass_tenant_context(self):
        async def run_chat_agent():
            return await run_agent(
                "Show me all students",
                uuid4(),
                "gemini",
                "gemini-test",
                [],
            )

        graph = SimpleNamespace(
            ainvoke=AsyncMock(return_value={"final_answer": "Students"}),
        )

        with (
            patch("app.agent.graph.agent_graph", graph),
        ):
            answer = asyncio.run(run_chat_agent())

        self.assertEqual(answer, "Students")
        state = graph.ainvoke.await_args.args[0]
        self.assertNotIn("tenant_id", state)
        self.assertNotIn("branch_id", state)


if __name__ == "__main__":
    unittest.main()
