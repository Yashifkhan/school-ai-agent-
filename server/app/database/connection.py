import logging

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.core.config import settings

logger = logging.getLogger(__name__)

engine = None
SessionLocal = None


def connect_database():

    global engine, SessionLocal

    if not settings.IS_DB_CONNECT:
        logger.info(
            "Database connection is disabled; set IS_DB_CONNECT=true to enable it."
        )
        return

    logger.info("Connecting to the configured PostgreSQL database.")

    try:
        database_url = (
            f"postgresql+psycopg://"
            f"{settings.DB_USER}:{settings.SUPABASE_PASSWORD}"
            f"@{settings.DB_HOST}:{settings.DB_PORT}"
            f"/{settings.DB_NAME}"
        )

        engine = create_engine(
            database_url,
            pool_pre_ping=True
        )

        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))

        SessionLocal = sessionmaker(
            bind=engine,
            autoflush=False,
            autocommit=False
        )

    except Exception:
        failed_engine = engine
        engine = None
        SessionLocal = None
        logger.exception("Database connection failed.")
        if failed_engine is not None:
            try:
                failed_engine.dispose()
            except Exception:
                logger.exception("Failed to dispose the database engine.")
        raise

    logger.info("Database connected successfully.")

def close_database():

    global engine, SessionLocal

    if engine is not None:
        engine.dispose()

        engine = None
        SessionLocal = None

        logger.info("PostgreSQL connection closed")