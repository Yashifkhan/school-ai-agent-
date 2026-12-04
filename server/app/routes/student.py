import logging

from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy.orm import Session

from app.database.dependencies import get_db
from app.services.student_service import (
    get_all_students as fetch_all_students,
    get_student_by_id as fetch_student_by_id,
    search_students as search_students_service,
)

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/api/v1/students",
    tags=["Students"]
)


@router.get("/")
def get_students(
    branch_id: int = Query(..., gt=0),
    db: Session = Depends(get_db),
):
    logger.info("Student controller: GET / requested.")
    students = fetch_all_students(db, branch_id=branch_id)
    logger.info(
        "Student controller: returning %d student records.",
        len(students),
    )
    return [
        {
            "student_id": student.student_id,
            "first_name": student.first_name,
            "last_name": student.last_name,
            "age": student.age,
            "email": student.email,
            "created_at": student.created_at,
        }
        for student in students
    ]


@router.get("/query")
def search_students_api(
    name: list[str] | None = Query(default=None),
    class_name: list[str] | None = Query(default=None),
    email: list[str] | None = Query(default=None),
    db: Session = Depends(get_db),
):
    if not name and not class_name and not email:
        raise HTTPException(
            status_code=400,
            detail="Provide name, class_name or email",
        )

    logger.info(
        "Student controller: search requested; name_filters=%d, "
        "class_filters=%d, email_filters=%d",
        len(name or []),
        len(class_name or []),
        len(email or []),
    )
    students = search_students_service(
        db,
        name=name,
        class_name=class_name,
        email=email,
    )
    logger.info(
        "Student controller: search returned %d student records.",
        len(students),
    )
    return students


@router.get("/{student_id}")
def get_student(student_id: int, db: Session = Depends(get_db)):
    logger.info("Student controller: GET by id requested.")
    student = fetch_student_by_id(db, student_id)

    if not student:
        raise HTTPException(
            status_code=404,
            detail="Student not found"
        )

    return student