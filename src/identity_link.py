"""关联写入逻辑：#2620 匿名 ID 与认证后会员身份关联。

任务编码：S3-TRK-008。任务描述逐字要点：

- 服务端建 track_identity_link（anon_id、contact_id、linked_at、source），
  收到 auth_success 事件时写入关联；
- 一个 anon_id 只能关联一个联系人，已关联的 anon_id 再出现不同联系人时
  记录冲突，不覆盖原关联；
- 原始事件不改写，汇总层（S3-TRK-009）按关联把认证前的匿名事件归到
  联系人名下；
- 之后的事件由服务端按 token 填写 contact_id。

本模块三条不变量（测试逐条覆盖）：

1. ``link_on_auth_success``：无关联时插一条；重复同一联系人时幂等，
   不新增行、不改 linked_at；不同联系人时只写冲突行，原关联行一个
   字段都不改（连 updated_at 都不动）。
2. ``ingest_event``：原始事件只 INSERT，永不 UPDATE 已有行；认证后
   事件的 contact_id 由调用方按 token 解析后在插入时一次填好。
3. ``resolve_contact_for_event``：只读查询，供汇总层归因用；不写
   任何表，不回填原始事件。
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Callable

from sqlalchemy.orm import Session

from src.models import TrackIdentityConflict, TrackIdentityLink, TrackRawEvent


def _now() -> datetime:
    return datetime.now(timezone.utc)


def link_on_auth_success(
    session: Session,
    *,
    org_id: uuid.UUID,
    site_id: uuid.UUID,
    anon_id: uuid.UUID,
    contact_id: uuid.UUID,
    source: str = "auth_success",
    now: datetime | None = None,
) -> tuple[TrackIdentityLink, bool, TrackIdentityConflict | None]:
    """收到 auth_success 事件时写入关联。

    返回 ``(link, created, conflict)``：

    - 无未删除关联：新建一条，``created=True``，``conflict=None``。
    - 已有关联且联系人相同：幂等返回原行，``created=False``，
      ``conflict=None``，原行不做任何改动。
    - 已有关联且联系人不同：写一条冲突记录，``created=False``，
      ``conflict`` 为新建的冲突行；原关联行不覆盖、不改动。
    """
    moment = now or _now()
    existing = (
        session.query(TrackIdentityLink)
        .filter(
            TrackIdentityLink.anon_id == anon_id,
            TrackIdentityLink.deleted_at.is_(None),
        )
        .first()
    )
    if existing is not None:
        if existing.contact_id == contact_id:
            return existing, False, None
        conflict = TrackIdentityConflict(
            org_id=org_id,
            site_id=site_id,
            anon_id=anon_id,
            existing_contact_id=existing.contact_id,
            attempted_contact_id=contact_id,
            occurred_at=moment,
            source=source,
        )
        session.add(conflict)
        session.commit()
        return existing, False, conflict
    link = TrackIdentityLink(
        org_id=org_id,
        site_id=site_id,
        anon_id=anon_id,
        contact_id=contact_id,
        linked_at=moment,
        source=source,
    )
    session.add(link)
    session.commit()
    return link, True, None


def handle_auth_success(
    session: Session,
    *,
    org_id: uuid.UUID,
    site_id: uuid.UUID,
    event: dict,
    now: datetime | None = None,
) -> tuple[TrackIdentityLink, bool, TrackIdentityConflict | None]:
    """服务端收到 auth_success 事件的入口：先写关联，再把事件本身记一
    行原始事件（contact_id 在插入时一次填好，之后不再改写）。

    ``event`` 形如 ``{"anon_id": <uuid>, "contact_id": <uuid>,
    "source": "auth_success", "occurred_at": <datetime>}``。
    """
    link, created, conflict = link_on_auth_success(
        session,
        org_id=org_id,
        site_id=site_id,
        anon_id=event["anon_id"],
        contact_id=event["contact_id"],
        source=event.get("source", "auth_success"),
        now=now,
    )
    record_raw_event(
        session,
        org_id=org_id,
        site_id=site_id,
        anon_id=event["anon_id"],
        event_name="auth_success",
        contact_id=event["contact_id"],
        occurred_at=event.get("occurred_at"),
        payload={"source": event.get("source", "auth_success")},
    )
    return link, created, conflict


def record_raw_event(
    session: Session,
    *,
    org_id: uuid.UUID,
    site_id: uuid.UUID,
    anon_id: uuid.UUID,
    event_name: str,
    contact_id: uuid.UUID | None = None,
    occurred_at: datetime | None = None,
    payload: dict | None = None,
) -> TrackRawEvent:
    """只插入一行原始事件。调用方在插入时决定 contact_id（认证前为
    None，认证后由服务端按 token 填好）；本函数永不 UPDATE 已有行。"""
    row = TrackRawEvent(
        org_id=org_id,
        site_id=site_id,
        anon_id=anon_id,
        contact_id=contact_id,
        event_name=event_name,
        occurred_at=occurred_at or _now(),
        payload=payload,
    )
    session.add(row)
    session.commit()
    return row


def ingest_event(
    session: Session,
    *,
    org_id: uuid.UUID,
    site_id: uuid.UUID,
    event: dict,
    token_to_contact: Callable[[str | None], uuid.UUID | None],
) -> TrackRawEvent:
    """服务端收一条 SDK 事件：按 token 解析出联系人，在插入时一次填好
    contact_id；token 解析不到时 contact_id 为 None（匿名事件）。

    ``event`` 形如 ``{"anon_id": <uuid>, "event_name": <str>,
    "token": <str|None>, "occurred_at": <datetime>, "payload": <dict>}``。
    本函数只 INSERT，不 UPDATE 任何已有行。
    """
    contact_id = token_to_contact(event.get("token"))
    return record_raw_event(
        session,
        org_id=org_id,
        site_id=site_id,
        anon_id=event["anon_id"],
        event_name=event["event_name"],
        contact_id=contact_id,
        occurred_at=event.get("occurred_at"),
        payload=event.get("payload"),
    )


def resolve_contact_for_event(
    session: Session,
    *,
    anon_id: uuid.UUID,
) -> uuid.UUID | None:
    """汇总层（S3-TRK-009）归因用：按 anon_id 查当前关联的联系人。

    只读，不写任何表，不回填原始事件；无关联时返回 None。
    """
    link = (
        session.query(TrackIdentityLink)
        .filter(
            TrackIdentityLink.anon_id == anon_id,
            TrackIdentityLink.deleted_at.is_(None),
        )
        .first()
    )
    return link.contact_id if link is not None else None
