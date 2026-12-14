from sqlalchemy import event, inspect
from sqlalchemy.orm import Session

from fastapi_tutorial.models import (
    AuditLog,
    PasswordResetToken,
    Post,
    RefreshToken,
    UserSession,
)

AUDIT_EXCLUDED_MODELS = (
    AuditLog,
    UserSession,
    RefreshToken,
    PasswordResetToken,
)

AUDIT_SENSITIVE_FIELDS = frozenset(
    {
        "password_hash",
        "token_hash",
        "secret_key",
        "access_token",
        "refresh_token",
    }
)


def json_safe(value):
    if value is None or isinstance(value, (str, int, float, bool)):
        return value

    return str(value)


@event.listens_for(Session, "before_flush")
def capture_model_changes(session, flush_context, instances):
    pending = session.info.setdefault("pending_audit_logs", [])

    # New records
    for obj in session.new:
        if isinstance(obj, AUDIT_EXCLUDED_MODELS):
            continue

        mapper = inspect(obj).mapper

        pending.append(
            {
                "object": obj,
                "table_name": mapper.local_table.name,
                "action": "created",
                "changes": {
                    attr.key: json_safe(getattr(obj, attr.key))
                    for attr in mapper.column_attrs
                    if attr.key != "id" and attr.key not in AUDIT_SENSITIVE_FIELDS
                },
            }
        )

    # Updated records
    for obj in session.dirty:
        if isinstance(obj, AUDIT_EXCLUDED_MODELS):
            continue

        if not session.is_modified(obj, include_collections=False):
            continue

        state = inspect(obj)
        changes = {}

        for attr in state.mapper.column_attrs:
            if attr.key in AUDIT_SENSITIVE_FIELDS:
                continue

            history = state.attrs[attr.key].history

            if history.has_changes():
                changes[attr.key] = {
                    "old": [json_safe(value) for value in history.deleted],
                    "new": [json_safe(value) for value in history.added],
                }

        if changes:
            pending.append(
                {
                    "object": obj,
                    "table_name": state.mapper.local_table.name,
                    "action": "updated",
                    "changes": changes,
                }
            )

    # Deleted records
    for obj in session.deleted:
        if isinstance(obj, AUDIT_EXCLUDED_MODELS):
            continue

        mapper = inspect(obj).mapper

        pending.append(
            {
                "object": obj,
                "table_name": mapper.local_table.name,
                "action": "deleted",
                "changes": None,
            }
        )


@event.listens_for(Session, "after_flush_postexec")
def write_audit_logs(session, flush_context):
    pending = session.info.pop("pending_audit_logs", [])

    for item in pending:
        obj = item["object"]

        session.add(
            AuditLog(
                table_name=item["table_name"],
                record_id=str(obj.id),
                action=item["action"],
                changes=item["changes"],
            )
        )


@event.listens_for(Post, "after_insert")
def post_created(mapper, connection, target):
    print(f"Post created: {target.id}")


@event.listens_for(Post, "after_update")
def post_updated(mapper, connection, target):
    print(f"Post updated: {target.id}")


@event.listens_for(Post, "after_delete")
def post_deleted(mapper, connection, target):
    print(f"Post deleted: {target.id}")
