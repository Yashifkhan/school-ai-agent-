
from sqlalchemy import (
    Column,
    Integer,
    String,
    SmallInteger,
    DateTime,
    ForeignKey,
    func
)


from app.database.base import Base


class Branch(Base):
    __tablename__ = "branches"

    id = Column(Integer, primary_key=True, index=True)

    branch_name = Column(String(100), nullable=False)

    location = Column(String(150), nullable=True)

    outlet_id = Column(
        Integer,
        ForeignKey("outlets.id"),
        nullable=True
    )

    email = Column(String(255), unique=True, nullable=True)

    mobile_number = Column(String(20), nullable=True)

    password = Column(String(255), nullable=True)

    status = Column(SmallInteger, default=1, nullable=False)

    created_at = Column(
        DateTime,
        server_default=func.now(),
        nullable=False
    )

    updated_at = Column(
        DateTime,
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False
    )



