import asyncio
import unittest
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import Mock, patch

from fastapi import HTTPException

from app.main import BranchLoginRequest, login_branch
from app.services.db_function import authenticate_branch, get_branch_by_id


class BranchAuthTests(unittest.TestCase):
    def test_authentication_requires_one_exact_identifier_and_password_match(self):
        db = Mock()
        db.scalars.return_value.all.return_value = [2]
        branch = SimpleNamespace(id=2, branch_name="North Campus")

        with patch(
            "app.services.db_function.get_branch_by_id",
            return_value=branch,
        ) as fetch_branch:
            result = authenticate_branch(
                db,
                identifier="  north@example.test ",
                password="pass word",
            )

        self.assertIs(result, branch)
        fetch_branch.assert_called_once_with(
            db,
            branch_id=2,
            trace_id=None,
        )
        statement = db.scalars.call_args.args[0]
        sql = str(statement)
        self.assertIn("branches.email =", sql)
        self.assertIn("branches.mobile_number =", sql)
        self.assertIn("branches.password =", sql)
        self.assertTrue(sql.startswith("SELECT branches.id"))

    def test_authentication_rejects_ambiguous_identifier_matches(self):
        db = Mock()
        db.scalars.return_value.all.return_value = [2, 3]

        with patch("app.services.db_function.get_branch_by_id") as fetch_branch:
            result = authenticate_branch(
                db,
                identifier="555-0100",
                password="pass word",
            )

        self.assertIsNone(result)
        fetch_branch.assert_not_called()

    def test_branch_lookup_does_not_select_password(self):
        db = Mock()
        db.scalars.return_value.first.return_value = SimpleNamespace(id=2)

        get_branch_by_id(db, branch_id=2)

        statement = db.scalars.call_args.args[0]
        selected_columns = str(statement).split("FROM", maxsplit=1)[0]
        self.assertIn("branches.branch_name", selected_columns)
        self.assertIn("branches.updated_at", selected_columns)
        self.assertNotIn("branches.password", selected_columns)

    def test_login_response_contains_branch_profile_without_password(self):
        db = Mock()
        branch = SimpleNamespace(
            id=2,
            branch_name="North Campus",
            location="North District",
            outlet_id=4,
            email="north@example.test",
            mobile_number="555-0100",
            status=1,
            created_at=datetime(2026, 1, 2, 3, 4, 5),
            updated_at=datetime(2026, 1, 3, 4, 5, 6),
        )

        with patch(
            "app.main.authenticate_branch",
            return_value=branch,
        ) as authenticate:
            response = asyncio.run(login_branch(
                BranchLoginRequest(
                    identifier="north@example.test",
                    password="pass word",
                ),
                db,
            ))

        authenticate.assert_called_once_with(
            db,
            identifier="north@example.test",
            password="pass word",
        )
        self.assertEqual(
            response.model_dump(),
            {
                "branch_id": 2,
                "branch_name": "North Campus",
                "location": "North District",
                "outlet_id": 4,
                "email": "north@example.test",
                "mobile_number": "555-0100",
                "status": 1,
                "created_at": datetime(2026, 1, 2, 3, 4, 5),
                "updated_at": datetime(2026, 1, 3, 4, 5, 6),
            },
        )
        self.assertNotIn("password", response.model_dump())

    def test_login_uses_same_error_for_invalid_credentials(self):
        db = Mock()

        with (
            patch("app.main.authenticate_branch", return_value=None),
            self.assertRaises(HTTPException) as raised,
        ):
            asyncio.run(login_branch(
                BranchLoginRequest(identifier="unknown", password="wrong"),
                db,
            ))

        self.assertEqual(raised.exception.status_code, 401)
        self.assertEqual(
            raised.exception.detail,
            "Invalid branch email/mobile number or password.",
        )


if __name__ == "__main__":
    unittest.main()
