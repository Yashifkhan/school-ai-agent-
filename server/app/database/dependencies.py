from fastapi import HTTPException, status

from app.database import connection


def get_db():

    if connection.SessionLocal is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database connection is disabled or unavailable"
        )

    db = connection.SessionLocal()

    try:
        yield db

    finally:
        db.close()