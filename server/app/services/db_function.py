
import logging

from sqlalchemy import or_, select
from sqlalchemy.orm import Session, load_only

from app.models.branch import Branch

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
