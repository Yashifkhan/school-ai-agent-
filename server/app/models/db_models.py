
from sqlalchemy import Column, Integer, String, ForeignKey,DateTime
from app.database.base import Base
from sqlalchemy.sql import func


class Class(Base):
    __tablename__ = "classes"

    id = Column(Integer, primary_key=True, index=True)
    class_name = Column(String(50), nullable=False)

    branch_id = Column(
        Integer,
        ForeignKey("branches.id"),
        nullable=False
    )


class StudentClass(Base):
    __tablename__ = "student_classes"

    id = Column(Integer, primary_key=True, index=True)

    student_id = Column(
        Integer,
        ForeignKey("students.student_id"),
        nullable=False
    )

    class_id = Column(
        Integer,
        ForeignKey("classes.id"),
        nullable=False
    )

    created_at = Column(DateTime, server_default=func.now())
