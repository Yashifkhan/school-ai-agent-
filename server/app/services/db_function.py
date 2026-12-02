
import logging

from sqlalchemy import select
from sqlalchemy.orm import Session, load_only

from app.models.branch import Branch

logger = logging.getLogger(__name__)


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
            .options(load_only(
                Branch.id,
                Branch.branch_name,
                Branch.location,
                Branch.outlet_id,
                Branch.email,
                Branch.mobile_number,
                Branch.status,
                Branch.created_at,
                Branch.updated_at,
            ))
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
