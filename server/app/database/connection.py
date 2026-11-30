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
        logger.info("Database connection disabled")
        return

    database_url = (
        f"postgresql+psycopg://"
        f"{settings.DB_USER}:{settings.DB_PASSWORD}"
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

    logger.info("PostgreSQL connected successfully")



def close_database():

    global engine, SessionLocal

    if engine is not None:
        engine.dispose()

        engine = None
        SessionLocal = None

        logger.info("PostgreSQL connection closed")