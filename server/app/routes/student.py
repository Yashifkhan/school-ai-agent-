from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import select, or_

from app.database.dependencies import get_db
from app.models.student import Student


router = APIRouter(
    prefix="/api/v1/students",
    tags=["Students"]
)


# 1. Get all students
@router.get("/")
def get_students(db: Session = Depends(get_db)):

    return db.scalars(
        select(Student)
    ).all()


# 2. Search students with multiple filters
@router.get("/query")
def search_students(
    name: list[str] | None = Query(default=None),
    class_name: list[str] | None = Query(default=None),
    email: list[str] | None = Query(default=None),
    db: Session = Depends(get_db)
):

    conditions = []

    # Multiple names: match first or last name
    if name:
        conditions.append(
            or_(*[
                or_(
                    Student.first_name.ilike(f"%{value}%"),
                    Student.last_name.ilike(f"%{value}%")
                )
                for value in name
            ])
        )

    # Multiple classes
    if class_name:
        conditions.append(
            or_(*[
                Student.class_name.ilike(f"%{value}%")
                for value in class_name
            ])
        )

    # Multiple emails
    if email:
        conditions.append(
            or_(*[
                Student.email.ilike(f"%{value}%")
                for value in email
            ])
        )

    if not conditions:
        raise HTTPException(
            status_code=400,
            detail="Provide name, class_name or email"
        )

    statement = select(Student).where(*conditions)

    return db.scalars(statement).all()


# 3. Get student by ID
@router.get("/{student_id}")
def get_student(
    student_id: int,
    db: Session = Depends(get_db)
):

    student = db.get(Student, student_id)

    if not student:
        raise HTTPException(
            status_code=404,
            detail="Student not found"
        )

    return student