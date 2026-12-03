
import logging

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, load_only

from app.models.branch import Branch
from app.models.db_models import Class, StudentClass
from app.models.student import Student

logger = logging.getLogger(__name__)


BRANCH_LOOKUP_COLUMNS = (
    Branch.id,
    Branch.branch_name,
    Branch.location,
    Branch.outlet_id,
    Branch.email,
    Branch.mobile_number,
    Branch.status,
    Branch.created_at,
    Branch.updated_at,
)


def get_branch_by_id(
    db: Session,
    branch_id: int,
    trace_id: str | None = None
):
    print("Get branch by ID function executed")
    print("Branch ID:", branch_id)

    logger.info(
        "Branch service trace [%s]: fetching branch ID [%s].",
        trace_id or "controller",
        branch_id,
    )

    try:
        stmt = (
            select(Branch)
            .options(load_only(*BRANCH_LOOKUP_COLUMNS))
            .where(Branch.id == branch_id)
        )

        branch = db.scalars(stmt).first()

        if not branch:
            logger.warning(
                "Branch service trace [%s]: branch ID [%s] not found.",
                trace_id or "controller",
                branch_id,
            )
            return None

        logger.info(
            "Branch service trace [%s]: branch retrieved successfully.",
            trace_id or "controller",
        )

        return branch

    except Exception:
        logger.exception(
            "Branch service trace [%s]: failed to retrieve branch.",
            trace_id or "controller",
        )
        raise


def authenticate_branch(
    db: Session,
    identifier: str,
    password: str,
    trace_id: str | None = None,
):
    logger.info(
        "Branch service trace [%s]: checking branch credentials.",
        trace_id or "controller",
    )

    try:
        normalized_identifier = identifier.strip()
        stmt = (
            select(Branch.id)
            .where(
                or_(
                    Branch.email == normalized_identifier,
                    Branch.mobile_number == normalized_identifier,
                ),
                Branch.password == password,
            )
            .limit(2)
        )
        matching_branch_ids = db.scalars(stmt).all()

        if len(matching_branch_ids) != 1:
            logger.warning(
                "Branch service trace [%s]: credentials did not identify "
                "one branch.",
                trace_id or "controller",
            )
            return None

        return get_branch_by_id(
            db,
            branch_id=matching_branch_ids[0],
            trace_id=trace_id,
        )
    except Exception:
        logger.exception(
            "Branch service trace [%s]: failed to check credentials.",
            trace_id or "controller",
        )
        raise



# get the class of branch

def get_all_classes_by_branch(
    db: Session,
    branch_id: int,
    trace_id: str | None = None
):
    """
    Get all classes belonging to a specific branch.
    """

    print("classes get function run ")

    log_id = trace_id or "controller"
    print("branch_id -->> ",branch_id)

    try:
        logger.info(
            "[%s] Fetching classes for branch_id=%s",
            log_id,
            branch_id
        )

        stmt = (
            select(Class)
            .where(Class.branch_id == branch_id)
            .order_by(Class.id)
        )

        classes = db.scalars(stmt).all()

        logger.info(
            "[%s] Retrieved %s classes for branch_id=%s",
            log_id,
            len(classes),
            branch_id
        )
        print("get this classes",classes)

        return classes

    except Exception:
        logger.exception(
            "[%s] Error fetching classes for branch_id=%s",
            log_id,
            branch_id
        )
        raise


def get_students_by_class(
    db: Session,
    class_name: str,
    branch_id: int,
    student_name: str | None = None,
    trace_id: str | None = None
):
    log_id = trace_id or "controller"

    try:
        stmt = (
            select(Student)
            .join(
                StudentClass,
                Student.student_id == StudentClass.student_id
            )
            .join(
                Class,
                StudentClass.class_id == Class.id
            )
            .where(
                Class.class_name.ilike(class_name),
                Class.branch_id == branch_id,
            )
        )

        if student_name:
            for name_part in student_name.split():
                stmt = stmt.where(
                    or_(
                        Student.first_name.ilike(f"%{name_part}%"),
                        Student.last_name.ilike(f"%{name_part}%"),
                    )
                )

        stmt = stmt.order_by(Student.student_id)

        students = db.scalars(stmt).all()

        logger.info(
            "[%s] Retrieved %s students",
            log_id,
            len(students)
        )

        return students

    except Exception:
        logger.exception(
            "[%s] Error fetching students",
            log_id
        )
        raise


def get_student_count_by_class(
    db: Session,
    class_name: str,
    branch_id: int,
    trace_id: str | None = None
):
    log_id = trace_id or "controller"

    try:
        stmt = (
            select(func.count(Student.student_id))
            .join(
                StudentClass,
                Student.student_id == StudentClass.student_id
            )
            .join(
                Class,
                StudentClass.class_id == Class.id
            )
            .where(
                Class.class_name.ilike(class_name),
                Class.branch_id == branch_id,
            )
        )

        total_students = db.scalar(stmt)

        logger.info(
            "[%s] Total students=%s",
            log_id,
            total_students
        )

        return total_students or 0

    except Exception:
        logger.exception(
            "[%s] Error counting students",
            log_id
        )
        raise
