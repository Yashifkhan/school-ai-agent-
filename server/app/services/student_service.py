
import logging

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session, load_only
from app.database import connection as database_connection

from app.models.student import Student
from app.models.student_branch_mapping import StudentBranchMapping

logger = logging.getLogger(__name__)



def get_all_students(
    db: Session,
    branch_id: int,
    trace_id: str | None = None
):
    print("All students function executed")
    print("Branch ID:", branch_id)

    logger.info(
        "Student service trace [%s]: querying students for branch [%s].",
        trace_id or "controller",
        branch_id,
    )

    try:
        stmt = (
            select(Student)
            .options(load_only(
                Student.student_id,
                Student.first_name,
                Student.last_name,
                Student.age,
                Student.email,
                Student.created_at,
                raiseload=True,
            ))
            .join(
                StudentBranchMapping,
                Student.student_id == StudentBranchMapping.student_id
            )
            .where(
                StudentBranchMapping.branch_id == branch_id
            )
        )

        students = db.scalars(stmt).all()

        logger.info(
            "Student service trace [%s]: returned %d students for branch [%s].",
            trace_id or "controller",
            len(students),
            branch_id,
        )

        print("Total students:", len(students))

        return students

    except Exception:
        logger.exception(
            "Student service trace [%s]: failed to query students.",
            trace_id or "controller",
        )
        raise

def search_students(
    db: Session,
    first_name: str | None = None,
    last_name: str | None = None,
    age: int | None = None,
    class_name: str | None = None,
    email: str | None = None,
    trace_id: str | None = None
):
    print("Search students function executed")
    print("Search parameters:", {
        "first_name": first_name,
        "last_name": last_name,
        "age": age,
        "class_name": class_name,
        "email": email
    })

    logger.info(
        "Student search trace [%s]: searching students",
        trace_id or "controller"
    )

    try:
        query = select(Student)

        filters = []

        if first_name:
            filters.append(
                Student.first_name.ilike(f"%{first_name.strip()}%")
            )

        if last_name:
            filters.append(
                Student.last_name.ilike(f"%{last_name.strip()}%")
            )

        if age is not None:
            filters.append(Student.age == age)

        if class_name:
            filters.append(
                Student.class_name.ilike(f"%{class_name.strip()}%")
            )

        if email:
            filters.append(
                Student.email.ilike(f"%{email.strip()}%")
            )

        if not filters:
            raise ValueError("Provide at least one search parameter")

        query = query.where(and_(*filters))

        students = db.scalars(query).all()

        logger.info(
            "Student search trace [%s]: found %d students",
            trace_id or "controller",
            len(students)
        )

        print("Students found:", len(students))

        return students

    except Exception:
        logger.exception(
            "Student search trace [%s]: failed",
            trace_id or "controller"
        )
        raise




# test function for get the all student recond from db 
def test_get_all_students():

    database_connection.connect_database()

    if database_connection.SessionLocal is None:
        raise RuntimeError("Database connection failed")

    db = database_connection.SessionLocal()

    try:
        print("\nTesting get_all_students()")

        students = get_all_students(
            db=db,
            branch_id=2,
            trace_id="TEST001"
        )

        # Verify function output
        assert students is not None

        print("\nSUCCESS: Function executed properly")
        print("Total students:", len(students))
        print("students retrev from db ->>",students)
        for student in students:
            print({
            "student_id": student.student_id,
            "first_name": student.first_name,
            "last_name": student.last_name,
            "age": student.age,
            "class_name": student.class_name,
            "email": student.email
        })
    except Exception as error:
        print("TEST FAILED:", error)
        raise

    finally:
        db.close()
        database_connection.close_database()



# test function serch the student based on the query name email class 
def test_search_students():

    database_connection.connect_database()

    if database_connection.SessionLocal is None:
        raise RuntimeError("Database connection failed")

    db = database_connection.SessionLocal()

    try:
        print("\nTesting search_students()")

        students = search_students(
            db,
            # first_name="Aarav",
            # last_name="Sharma",
            # age=15,
            class_name="10th",
            # email="gmail.com",
            # trace_id="SEARCH001"
        )

        # Verify function output
        assert students is not None

        print("\nSUCCESS: Search function executed properly")
        print("Total students found:", len(students))
        print("Students retrieved from DB ->>", students)

        for student in students:
            print({
                "student_id": student.student_id,
                "first_name": student.first_name,
                "last_name": student.last_name,
                "age": student.age,
                "class_name": student.class_name,
                "email": student.email
            })

    except Exception as error:
        print("TEST FAILED:", error)
        raise

    finally:
        db.close()
        database_connection.close_database()




if __name__ == "__main__":
    test_get_all_students()
#    test_search_students()





def get_student_by_id(db: Session, student_id: int):
    return db.get(Student, student_id)


# def search_students(
#     db: Session,
#     name: list[str] | None = None,
#     class_name: list[str] | None = None,
#     email: list[str] | None = None,
#     trace_id: str | None = None,
# ):
#     conditions = []

#     name_conditions = []
#     for value in name or []:
#         parts = value.strip().split()
#         if not parts:
#             continue
#         if len(parts) > 1:
#             name_conditions.append(
#                 and_(
#                     Student.first_name.ilike(f"%{parts[0]}%"),
#                     Student.last_name.ilike(f"%{' '.join(parts[1:])}%"),
#                 )
#             )
#         else:
#             name_conditions.append(
#                 or_(
#                     Student.first_name.ilike(f"%{parts[0]}%"),
#                     Student.last_name.ilike(f"%{parts[0]}%"),
#                 )
#             )

#     if name_conditions:
#         conditions.append(
#             or_(*name_conditions)
#         )

#     if class_name:
#         conditions.append(
#             or_(*[
#                 Student.class_name.ilike(f"%{value}%")
#                 for value in class_name
#             ])
#         )

#     if email:
#         conditions.append(
#             or_(*[
#                 Student.email.ilike(f"%{value}%")
#                 for value in email
#             ])
#         )

#     if not conditions:
#         return []

#     trace_label = trace_id or "controller"
#     logger.info(
#         "Student service trace [%s]: searching students; "
#         "name_filters=%d, class_filters=%d, email_filters=%d.",
#         trace_label,
#         len(name or []),
#         len(class_name or []),
#         len(email or []),
#     )
#     try:
#         students = db.scalars(
#             select(Student).where(*conditions)
#         ).all()
#     except Exception:
#         logger.exception(
#             "Student service trace [%s]: student search failed.",
#             trace_label,
#         )
#         raise

#     logger.info(
#         "Student service trace [%s]: search returned %d students.",
#         trace_label,
#         len(students),
#     )
#     return students
