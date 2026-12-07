from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.models.branch import Branch
from app.models.chat import Chat, Message


def create_chat(db: Session, branch_id: int) -> Chat | None:
    if db.get(Branch, branch_id) is None:
        return None

    chat = Chat(branch_id=branch_id)
    db.add(chat)
    db.commit()
    db.refresh(chat)
    return chat


def list_chats_with_messages(
    db: Session,
    branch_id: int,
) -> list[tuple[Chat, list[Message]]]:
    chats = db.scalars(
        select(Chat)
        .where(Chat.branch_id == branch_id)
        .order_by(Chat.updated_at.desc(), Chat.id.desc())
    ).all()
    if not chats:
        return []

    chat_ids = [chat.id for chat in chats]
    messages = db.scalars(
        select(Message)
        .where(Message.chat_id.in_(chat_ids))
        .order_by(Message.chat_id, Message.sequence)
    ).all()
    messages_by_chat: dict[int, list[Message]] = {chat_id: [] for chat_id in chat_ids}
    for message in messages:
        messages_by_chat[message.chat_id].append(message)

    return [(chat, messages_by_chat[chat.id]) for chat in chats]


def get_chat_with_messages(
    db: Session,
    chat_id: int,
    branch_id: int,
) -> tuple[Chat, list[Message]] | None:
    chat = db.scalar(
        select(Chat).where(
            Chat.id == chat_id,
            Chat.branch_id == branch_id,
        )
    )
    if chat is None:
        return None

    messages = db.scalars(
        select(Message)
        .where(Message.chat_id == chat.id)
        .order_by(Message.sequence)
    ).all()
    return chat, messages


def rename_chat(
    db: Session,
    chat_id: int,
    branch_id: int,
    title: str,
) -> Chat | None:
    chat = db.scalar(
        select(Chat)
        .where(Chat.id == chat_id, Chat.branch_id == branch_id)
        .with_for_update()
    )
    if chat is None:
        return None

    chat.title = title
    chat.updated_at = func.current_timestamp()
    try:
        db.commit()
        db.refresh(chat)
    except Exception:
        db.rollback()
        raise
    return chat


def delete_chat(db: Session, chat_id: int, branch_id: int) -> bool:
    chat = db.scalar(
        select(Chat)
        .where(Chat.id == chat_id, Chat.branch_id == branch_id)
        .with_for_update()
    )
    if chat is None:
        return False

    try:
        db.execute(delete(Message).where(Message.chat_id == chat_id))
        db.delete(chat)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return True


def _lock_chat(db: Session, chat_id: int) -> Chat:
    chat = db.scalar(
        select(Chat)
        .where(Chat.id == chat_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if chat is None:
        raise RuntimeError(f"Chat {chat_id} no longer exists.")
    return chat


def _next_sequence(db: Session, chat_id: int) -> int:
    return (
        db.scalar(
            select(func.max(Message.sequence)).where(Message.chat_id == chat_id)
        )
        or 0
    ) + 1


def _commit_message(db: Session, message: Message) -> None:
    try:
        db.add(message)
        db.commit()
    except Exception:
        db.rollback()
        raise


def save_user_message(
    db: Session,
    chat_id: int,
    query: str,
) -> None:
    chat = _lock_chat(db, chat_id)
    if not chat.title:
        chat.title = query[:255]
    chat.updated_at = func.current_timestamp()
    message = Message(
        chat_id=chat_id,
        role="user",
        content=query,
        sequence=_next_sequence(db, chat_id),
    )
    _commit_message(db, message)


def save_assistant_message(
    db: Session,
    chat_id: int,
    answer: str,
) -> None:
    chat = _lock_chat(db, chat_id)
    chat.updated_at = func.current_timestamp()
    message = Message(
        chat_id=chat_id,
        role="assistant",
        content=answer,
        sequence=_next_sequence(db, chat_id),
    )
    _commit_message(db, message)
