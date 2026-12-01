
import logging

from sqlalchemy import and_, select, or_
from sqlalchemy.orm import Session

from app.models.student import Student

logger = logging.getLogger(__name__)


def get_all_students(db: Session, trace_id: str | None = None):
    logger.info(
        "Student service trace [%s]: querying all students.",
        trace_id or "controller",
    )
    try:
        students = db.scalars(select(Student)).all()
    except Exception:
        logger.exception(
            "Student service trace [%s]: failed to query all students.",
            trace_id or "controller",
        )
        raise

    logger.info(
        "Student service trace [%s]: query returned %d students.",
        trace_id or "controller",
        len(students),
    )
    return students


def get_student_by_id(db: Session, student_id: int):
    return db.get(Student, student_id)


def search_students(
    db: Session,
    name: list[str] | None = None,
    class_name: list[str] | None = None,
    email: list[str] | None = None,
    trace_id: str | None = None,
):
    conditions = []

    name_conditions = []
    for value in name or []:
        parts = value.strip().split()
        if not parts:
            continue
        if len(parts) > 1:
            name_conditions.append(
                and_(
                    Student.first_name.ilike(f"%{parts[0]}%"),
                    Student.last_name.ilike(f"%{' '.join(parts[1:])}%"),
                )
            )
        else:
            name_conditions.append(
                or_(
                    Student.first_name.ilike(f"%{parts[0]}%"),
                    Student.last_name.ilike(f"%{parts[0]}%"),
                )
            )

    if name_conditions:
        conditions.append(
            or_(*name_conditions)
        )

    if class_name:
        conditions.append(
            or_(*[
                Student.class_name.ilike(f"%{value}%")
                for value in class_name
            ])
        )

    if email:
        conditions.append(
            or_(*[
                Student.email.ilike(f"%{value}%")
                for value in email
            ])
        )

    if not conditions:
        return []

    trace_label = trace_id or "controller"
    logger.info(
        "Student service trace [%s]: searching students; "
        "name_filters=%d, class_filters=%d, email_filters=%d.",
        trace_label,
        len(name or []),
        len(class_name or []),
        len(email or []),
    )
    try:
        students = db.scalars(
            select(Student).where(*conditions)
        ).all()
    except Exception:
        logger.exception(
            "Student service trace [%s]: student search failed.",
            trace_label,
        )
        raise

    logger.info(
        "Student service trace [%s]: search returned %d students.",
        trace_label,
        len(students),
    )
    return students
