import asyncio
import unittest
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

from app.agent.graph import agent_graph
from app.agent.class_names import normalize_class_name
from app.agent.nodes import classify_query_node
from app.main import app, run_agent
from app.schemas.routing import QueryClassification
from app.routes.student import get_students
from app.services.student_service import get_all_students


class StudentRosterTests(unittest.TestCase):
    def test_get_all_students_does_not_select_class_name(self):
        db = Mock()
        db.scalars.return_value.all.return_value = []

        get_all_students(db, branch_id=2)

        statement = db.scalars.call_args.args[0]
        self.assertNotIn("students.class_name", str(statement))

    def test_student_list_endpoint_omits_class_name(self):
        student = SimpleNamespace(
            student_id=1,
            first_name="Aarav",
            last_name="Sharma",
            age=12,
            class_name="Class 2",
            email="aarav@example.test",
            created_at=None,
        )

        with patch(
            "app.routes.student.fetch_all_students",
            return_value=[student],
        ):
            result = get_students(branch_id=2, db=Mock())

        self.assertEqual(
            result,
            [{
                "student_id": 1,
                "first_name": "Aarav",
                "last_name": "Sharma",
                "age": 12,
                "email": "aarav@example.test",
                "created_at": None,
            }],
        )

    def test_roster_query_uses_school_db_without_classifier_call(self):
        with patch("app.agent.nodes.classify_query") as classify:
            result = classify_query_node({"query": "Show me all students"})

        classify.assert_not_called()
        self.assertEqual(result["classification"].intent, "list_students")
        self.assertEqual(result["classification"].sources, ["school_db"])
        self.assertFalse(result["classification"].needs_clarification)

    def test_branch_info_query_uses_branch_tool_without_classifier_call(self):
        with patch("app.agent.nodes.classify_query") as classify:
            result = classify_query_node({"query": "get the our branch info"})

        classify.assert_not_called()
        self.assertEqual(result["classification"].intent, "branch_info")
        self.assertEqual(result["classification"].sources, ["school_db"])

    def test_branch_email_and_contact_number_use_branch_tool(self):
        queries = (
            "get the email of our branch",
            "get the number of our branch",
        )
        for query in queries:
            with self.subTest(query=query), patch(
                "app.agent.nodes.classify_query"
            ) as classify:
                result = classify_query_node({"query": query})

            classify.assert_not_called()
            self.assertEqual(result["classification"].intent, "branch_info")
            self.assertEqual(
                result["classification"].sources,
                ["school_db"],
            )

    def test_branch_classes_query_uses_school_db_without_classifier_call(self):
        with patch("app.agent.nodes.classify_query") as classify:
            result = classify_query_node({
                "query": "Show me all classes in our branch",
            })

        classify.assert_not_called()
        self.assertEqual(result["classification"].intent, "list_classes")
        self.assertEqual(result["classification"].sources, ["school_db"])

    def test_branch_class_count_query_uses_school_db_without_classifier_call(self):
        with patch("app.agent.nodes.classify_query") as classify:
            result = classify_query_node({
                "query": "How many classes are in our branch?",
            })

        classify.assert_not_called()
        self.assertEqual(result["classification"].intent, "class_count")
        self.assertEqual(result["classification"].sources, ["school_db"])

    def test_student_count_query_uses_school_db_without_classifier_call(self):
        with patch("app.agent.nodes.classify_query") as classify:
            result = classify_query_node({
                "query": "tell me how to many student in our branch",
            })

        classify.assert_not_called()
        self.assertEqual(result["classification"].intent, "student_count")
        self.assertEqual(result["classification"].sources, ["school_db"])

    def test_all_student_info_is_routed_to_roster_not_name_search(self):
        result = classify_query_node({"query": "get the all student info"})

        self.assertEqual(result["classification"].intent, "list_students")
        self.assertNotIn("student_search_filters", result)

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

        self.assertEqual(result["classification"].intent, "students_by_class")
        self.assertEqual(
            result["student_search_filters"],
            {"class_name": "10th"},
        )

    def test_class_number_variants_are_extracted_consistently(self):
        queries = (
            ("get the students in class 2", "2"),
            ("get the students in Class2", "2"),
            ("get the students in 2 class", "2"),
            ("get the students in two class", "two"),
            ("get the students in second class", "second"),
            ("get the students in 2nd class", "2nd"),
        )

        for query, class_name in queries:
            with self.subTest(query=query):
                result = classify_query_node({"query": query})

                self.assertEqual(
                    result["classification"].intent,
                    "students_by_class",
                )
                self.assertEqual(
                    result["student_search_filters"]["class_name"],
                    class_name,
                )

    def test_generic_phrase_before_class_is_not_used_as_student_name(self):
        result = classify_query_node({
            "query": "get the student they have in Class 2",
        })

        self.assertEqual(
            result["student_search_filters"],
            {"class_name": "2"},
        )
        self.assertEqual(
            result["classification"].intent,
            "students_by_class",
        )

    def test_class_name_normalization_matches_numeric_and_word_aliases(self):
        equivalent_names = (
            "Class 2",
            "Class2",
            "2 class",
            "2nd class",
            "two class",
            "second class",
        )

        self.assertEqual(
            {normalize_class_name(name) for name in equivalent_names},
            {"2"},
        )

    def test_all_student_info_for_a_class_is_not_treated_as_a_name(self):
        result = classify_query_node({
            "query": (
                "get the all students info this are teaching in class 3"
            ),
        })

        self.assertEqual(result["classification"].intent, "students_by_class")
        self.assertEqual(
            result["student_search_filters"],
            {"class_name": "3"},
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
                    "branch_id": 2,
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
            patch(
                "app.agent.source_nodes.get_branch_by_id",
                return_value=SimpleNamespace(id=2),
            ) as fetch_branch,
        ):
            result = asyncio.run(run_graph())

        session_factory.assert_called_once_with()
        fetch_branch.assert_called_once_with(
            db,
            branch_id=2,
            trace_id="roster-test",
        )
        fetch_students.assert_called_once_with(
            db,
            branch_id=2,
            trace_id="roster-test",
        )
        db.close.assert_called_once_with()
        self.assertEqual(result["classification"].intent, "list_students")
        self.assertTrue(result["final_answer"].startswith("Students (2):"))
        self.assertIn("Student ID: 1", result["final_answer"])
        self.assertIn("First name: Aarav", result["final_answer"])
        self.assertIn("Last name: Sharma", result["final_answer"])
        self.assertIn("Age: 12", result["final_answer"])
        self.assertNotIn("Class:", result["final_answer"])
        self.assertNotIn(
            "class_name",
            result["source_results"][0]["data"][0],
        )
        self.assertIn("Email: not-for-roster@example.test", result["final_answer"])

    def test_graph_returns_active_branch_information(self):
        db = Mock()
        branch = SimpleNamespace(
            id=2,
            branch_name="North Campus",
            location="North District",
            outlet_id=4,
            email="north@example.test",
            mobile_number="555-0100",
            status=0,
            created_at=datetime(2026, 1, 2, 3, 4, 5),
            updated_at=datetime(2026, 1, 3, 4, 5, 6),
        )

        async def run_graph():
            return await agent_graph.ainvoke(
                {
                    "query": "get the our branch info",
                    "conversation_id": "branch-info-test",
                    "branch_id": 2,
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
                "app.agent.source_nodes.get_branch_by_id",
                return_value=branch,
            ) as fetch_branch,
            patch(
                "app.agent.source_nodes.get_all_students",
            ) as fetch_students,
        ):
            result = asyncio.run(run_graph())

        fetch_branch.assert_called_once_with(
            db,
            branch_id=2,
            trace_id="branch-info-test",
        )
        fetch_students.assert_not_called()
        db.close.assert_called_once_with()
        self.assertEqual(
            result["final_answer"],
            "Branch ID: 2\n"
            "Branch name: North Campus\n"
            "Location: North District\n"
            "Outlet ID: 4\n"
            "Email: north@example.test\n"
            "Mobile number: 555-0100\n"
            "Status: 0\n"
            "Created at: 2026-01-02T03:04:05\n"
            "Updated at: 2026-01-03T04:05:06\n"
            "Password: Not shown for security.",
        )

    def test_graph_returns_student_count_for_active_branch(self):
        db = Mock()
        branch = SimpleNamespace(
            id=2,
            branch_name="North Campus",
            location="North District",
        )
        students = [SimpleNamespace(student_id=1), SimpleNamespace(student_id=2)]

        async def run_graph():
            return await agent_graph.ainvoke(
                {
                    "query": "tell me how to many student in our branch",
                    "conversation_id": "student-count-test",
                    "branch_id": 2,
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
                "app.agent.source_nodes.get_branch_by_id",
                return_value=branch,
            ),
            patch(
                "app.agent.source_nodes.get_all_students",
                return_value=students,
            ) as fetch_students,
        ):
            result = asyncio.run(run_graph())

        fetch_students.assert_called_once_with(
            db,
            branch_id=2,
            trace_id="student-count-test",
        )
        db.close.assert_called_once_with()
        self.assertEqual(
            result["final_answer"],
            "There are 2 students in North Campus.",
        )

    def test_graph_returns_classes_for_active_branch(self):
        db = Mock()
        branch = SimpleNamespace(id=2, branch_name="North Campus")
        classes = [
            SimpleNamespace(class_name="Grade 1"),
            SimpleNamespace(class_name="Grade 2"),
        ]

        async def run_graph():
            return await agent_graph.ainvoke(
                {
                    "query": "Show me all classes in our branch",
                    "conversation_id": "branch-classes-test",
                    "branch_id": 2,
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
                "app.agent.source_nodes.get_branch_by_id",
                return_value=branch,
            ),
            patch(
                "app.agent.source_nodes.get_all_classes_by_branch",
                return_value=classes,
            ) as fetch_classes,
        ):
            result = asyncio.run(run_graph())

        fetch_classes.assert_called_once_with(
            db,
            branch_id=2,
            trace_id="branch-classes-test",
        )
        db.close.assert_called_once_with()
        self.assertEqual(result["classification"].intent, "list_classes")
        self.assertEqual(
            result["final_answer"],
            "Classes (2):\n- Grade 1\n- Grade 2",
        )

    def test_graph_returns_class_count_for_active_branch(self):
        db = Mock()
        branch = SimpleNamespace(id=2, branch_name="North Campus")
        classes = [
            SimpleNamespace(class_name="Grade 1"),
            SimpleNamespace(class_name="Grade 2"),
        ]

        async def run_graph():
            return await agent_graph.ainvoke(
                {
                    "query": "How many classes are in our branch?",
                    "conversation_id": "branch-class-count-test",
                    "branch_id": 2,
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
                "app.agent.source_nodes.get_branch_by_id",
                return_value=branch,
            ),
            patch(
                "app.agent.source_nodes.get_all_classes_by_branch",
                return_value=classes,
            ) as fetch_classes,
        ):
            result = asyncio.run(run_graph())

        fetch_classes.assert_called_once_with(
            db,
            branch_id=2,
            trace_id="branch-class-count-test",
        )
        db.close.assert_called_once_with()
        self.assertEqual(result["classification"].intent, "class_count")
        self.assertEqual(
            result["final_answer"],
            "There are 2 classes in North Campus.",
        )

    def test_graph_supports_classifier_get_class_count_intent(self):
        db = Mock()
        branch = SimpleNamespace(id=2, branch_name="North Campus")
        classes = [SimpleNamespace(class_name="Grade 1")]
        llm_classification = QueryClassification(
            intent="get_class_count",
            sources=["school_db"],
            needs_clarification=False,
            clarification_question=None,
            reason="The user asked for the class count.",
        )

        async def run_graph():
            return await agent_graph.ainvoke(
                {
                    "query": "How many are there?",
                    "conversation_id": "llm-class-count-test",
                    "branch_id": 2,
                    "source_results": [],
                },
                config={"configurable": {"thread_id": str(uuid4())}},
            )

        with (
            patch(
                "app.agent.nodes.classify_query",
                return_value=llm_classification,
            ) as classify,
            patch(
                "app.agent.source_nodes.database_connection.SessionLocal",
                return_value=db,
            ),
            patch(
                "app.agent.source_nodes.get_branch_by_id",
                return_value=branch,
            ),
            patch(
                "app.agent.source_nodes.get_all_classes_by_branch",
                return_value=classes,
            ) as fetch_classes,
        ):
            result = asyncio.run(run_graph())

        classify.assert_called_once()
        fetch_classes.assert_called_once_with(
            db,
            branch_id=2,
            trace_id="llm-class-count-test",
        )
        self.assertEqual(
            result["final_answer"],
            "There is 1 class in North Campus.",
        )

    def test_graph_does_not_query_students_when_branch_is_missing(self):
        db = Mock()

        async def run_graph():
            return await agent_graph.ainvoke(
                {
                    "query": "Show me all students",
                    "conversation_id": "missing-branch-test",
                    "branch_id": 2,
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
                "app.agent.source_nodes.get_branch_by_id",
                return_value=None,
            ) as fetch_branch,
            patch(
                "app.agent.source_nodes.get_all_students",
            ) as fetch_students,
        ):
            result = asyncio.run(run_graph())

        fetch_branch.assert_called_once_with(
            db,
            branch_id=2,
            trace_id="missing-branch-test",
        )
        fetch_students.assert_not_called()
        db.close.assert_called_once_with()
        self.assertEqual(result["source_results"][0]["status"], "error")
        self.assertIn("Branch ID 2 was not found", result["final_answer"])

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

    def test_graph_gets_students_by_class(self):
        db = Mock()
        branch = SimpleNamespace(id=2, branch_name="North Campus")
        school_class = SimpleNamespace(id=15, class_name="Grade 10")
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
                    "query": "Show students named Anaya in class 10th",
                    "conversation_id": "student-class-search-test",
                    "branch_id": 2,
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
                "app.agent.source_nodes.get_branch_by_id",
                return_value=branch,
            ),
            patch(
                "app.agent.source_nodes.get_all_classes_by_branch",
                return_value=[school_class],
            ) as fetch_classes,
            patch(
                "app.agent.source_nodes.get_students_by_class",
                return_value=[student],
            ) as fetch_students,
        ):
            result = asyncio.run(run_graph())

        fetch_classes.assert_called_once_with(
            db,
            branch_id=2,
            trace_id="student-class-search-test",
        )
        fetch_students.assert_called_once_with(
            db=db,
            class_name="Grade 10",
            branch_id=2,
            student_name="Anaya",
            trace_id="student-class-search-test",
        )
        db.close.assert_called_once_with()
        self.assertEqual(result["classification"].intent, "students_by_class")
        self.assertIn("Students in Grade 10 (1)", result["final_answer"])
        self.assertIn("Class: 10th", result["final_answer"])
        self.assertIn("Anaya", result["final_answer"])

    def test_graph_lists_all_students_for_the_reported_class_query(self):
        db = Mock()
        branch = SimpleNamespace(id=3, branch_name="North Campus")
        school_class = SimpleNamespace(id=3, class_name="2nd class")
        student = SimpleNamespace(
            student_id=11,
            first_name="Rahul",
            last_name="Sharma",
            age=9,
            class_name="2nd class",
            email=None,
            created_at=None,
        )

        async def run_graph():
            return await agent_graph.ainvoke(
                {
                    "query": "get the student they have in Class 2",
                    "conversation_id": "student-class-roster-query-test",
                    "branch_id": 3,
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
                "app.agent.source_nodes.get_branch_by_id",
                return_value=branch,
            ),
            patch(
                "app.agent.source_nodes.get_all_classes_by_branch",
                return_value=[school_class],
            ),
            patch(
                "app.agent.source_nodes.get_students_by_class",
                return_value=[student],
            ) as fetch_students,
        ):
            result = asyncio.run(run_graph())

        fetch_students.assert_called_once_with(
            db=db,
            class_name="2nd class",
            branch_id=3,
            trace_id="student-class-roster-query-test",
        )
        self.assertEqual(
            result["classification"].intent,
            "students_by_class",
        )
        self.assertIn("Students in 2nd class (1)", result["final_answer"])
        self.assertIn("Rahul", result["final_answer"])

    def test_graph_counts_students_by_class(self):
        db = Mock()
        branch = SimpleNamespace(id=2, branch_name="North Campus")
        school_class = SimpleNamespace(id=15, class_name="Grade 3")

        async def run_graph():
            return await agent_graph.ainvoke(
                {
                    "query": "how many student in class 3",
                    "conversation_id": "student-class-count-test",
                    "branch_id": 2,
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
                "app.agent.source_nodes.get_branch_by_id",
                return_value=branch,
            ),
            patch(
                "app.agent.source_nodes.get_all_classes_by_branch",
                return_value=[school_class],
            ) as fetch_classes,
            patch(
                "app.agent.source_nodes.get_student_count_by_class",
                return_value=23,
            ) as count_students,
        ):
            result = asyncio.run(run_graph())

        fetch_classes.assert_called_once_with(
            db,
            branch_id=2,
            trace_id="student-class-count-test",
        )
        count_students.assert_called_once_with(
            db=db,
            class_name="Grade 3",
            branch_id=2,
            trace_id="student-class-count-test",
        )
        db.close.assert_called_once_with()
        self.assertEqual(
            result["classification"].intent,
            "student_count_by_class",
        )
        self.assertEqual(
            result["final_answer"],
            "There are 23 students in Grade 3.",
        )

    def test_non_roster_database_operations_report_unsupported(self):
        from app.agent.source_nodes import school_db_node

        result = school_db_node({
            "query": "Show Aarav's attendance",
            "source_results": [],
        })

        self.assertEqual(result["source_results"][0]["status"], "error")
        self.assertEqual(
            result["source_results"][0]["message"],
            "This query is not supported by the current school "
            "database integration.",
        )

    def test_student_roster_requires_branch_id(self):
        from app.agent.source_nodes import school_db_node

        state = {
            "query": "Show me all students",
            "source_results": [],
        }
        state.update(classify_query_node(state))

        with patch(
            "app.agent.source_nodes.database_connection.SessionLocal",
        ) as session_factory:
            result = school_db_node(state)

        session_factory.assert_not_called()
        self.assertEqual(result["source_results"][0]["status"], "error")
        self.assertEqual(
            result["source_results"][0]["message"],
            "A branch ID is required for this request.",
        )

    def test_graph_reports_database_not_connected(self):
        async def run_graph():
            return await agent_graph.ainvoke(
                {
                    "query": "Show me all students",
                    "branch_id": 2,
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
                    "branch_id": 2,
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

    def test_chat_agent_passes_branch_context_without_tenant_context(self):
        async def run_chat_agent():
            return await run_agent(
                "Show me all students",
                uuid4(),
                "gemini",
                "gemini-test",
                [],
                2,
            )

        graph = SimpleNamespace(
            ainvoke=AsyncMock(return_value={"final_answer": "Students"}),
        )

        with (
            patch("app.agent.graph.agent_graph", graph),
        ):
            answer = asyncio.run(run_chat_agent())

        self.assertEqual(answer, ("Students", None))
        state = graph.ainvoke.await_args.args[0]
        self.assertNotIn("tenant_id", state)
        self.assertEqual(state["branch_id"], 2)


if __name__ == "__main__":
    unittest.main()
