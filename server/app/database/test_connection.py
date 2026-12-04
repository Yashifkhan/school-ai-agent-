import unittest
from unittest.mock import MagicMock, patch

from app.database import connection as database_connection


class DatabaseConnectionTests(unittest.TestCase):
    def setUp(self):
        self.connect_enabled = patch.object(
            database_connection.settings,
            "IS_DB_CONNECT",
            True,
        )
        self.connect_enabled.start()
        database_connection.engine = None
        database_connection.SessionLocal = None

    def tearDown(self):
        if database_connection.engine is not None:
            database_connection.close_database()
        self.connect_enabled.stop()

    def test_successful_connection_is_logged(self):
        engine = MagicMock()

        with (
            patch(
                "app.database.connection.create_engine",
                return_value=engine,
            ),
            self.assertLogs("app.database.connection", level="INFO") as logs,
        ):
            database_connection.connect_database()

        self.assertIsNotNone(database_connection.SessionLocal)
        self.assertTrue(any(
            "Database connected successfully" in message
            for message in logs.output
        ))
        database_connection.close_database()

    def test_connection_failure_is_logged_and_reraised(self):
        engine = MagicMock()
        engine.connect.return_value.__enter__.side_effect = RuntimeError(
            "connection refused"
        )

        with (
            patch(
                "app.database.connection.create_engine",
                return_value=engine,
            ),
            self.assertLogs("app.database.connection", level="ERROR") as logs,
            self.assertRaisesRegex(RuntimeError, "connection refused"),
        ):
            database_connection.connect_database()

        engine.dispose.assert_called_once_with()
        self.assertIsNone(database_connection.engine)
        self.assertIsNone(database_connection.SessionLocal)
        self.assertTrue(any(
            "Database connection failed" in message
            for message in logs.output
        ))


if __name__ == "__main__":
    unittest.main()
