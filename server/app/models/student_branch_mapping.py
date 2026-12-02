
from sqlalchemy import Column, Integer, ForeignKey
# from app.database import Base
from app.database.base import Base


class StudentBranchMapping(Base):
    __tablename__ = "student_branch_mapping"

    id = Column(Integer, primary_key=True, index=True)

    student_id = Column(
        Integer,
        ForeignKey("students.student_id"),
        nullable=False
    )

    branch_id = Column(
        Integer,
        ForeignKey("branches.id"),
        nullable=False
    )