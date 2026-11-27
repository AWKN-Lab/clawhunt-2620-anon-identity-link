"""AC3：原始事件表中的 contact_id 不被回填改写（测试）。

平台验收标准逐字：
3. 原始事件表中的 contact_id 不被回填改写（测试）

任务描述逐字要点：原始事件不改写，汇总层（S3-TRK-009）按关联把认证前
的匿名事件归到联系人名下。
"""

from datetime import datetime, timezone

from src.identity_link import (
    ingest_event,
    link_on_auth_success,
    record_raw_event,
    resolve_contact_for_event,
)
from src.models import TrackRawEvent
from tests.conftest import ANON_1, CONTACT_1, ORG_A, SITE_A


def test_pre_auth_events_keep_null_contact_after_link(session):
    t0 = datetime(2026, 11, 27, 9, 0, 0, tzinfo=timezone.utc)
    e1 = record_raw_event(
        session, org_id=ORG_A, site_id=SITE_A, anon_id=ANON_1,
        event_name="page_view", contact_id=None, occurred_at=t0,
        payload={"page": "虚构页面"},
    )
    e2 = record_raw_event(
        session, org_id=ORG_A, site_id=SITE_A, anon_id=ANON_1,
        event_name="click", contact_id=None,
        occurred_at=datetime(2026, 11, 27, 9, 30, 0, tzinfo=timezone.utc),
        payload={"target": "虚构按钮"},
    )
    updated_before = (e1.updated_at, e2.updated_at)

    link_on_auth_success(
        session, org_id=ORG_A, site_id=SITE_A, anon_id=ANON_1, contact_id=CONTACT_1,
        now=datetime(2026, 11, 27, 10, 0, 0, tzinfo=timezone.utc),
    )

    # 认证前的匿名事件：contact_id 仍为 NULL，一个字段都不改。
    session.refresh(e1)
    session.refresh(e2)
    assert e1.contact_id is None
    assert e2.contact_id is None
    assert (e1.updated_at, e2.updated_at) == updated_before


def test_summary_layer_resolves_without_touching_raw_events(session):
    record_raw_event(
        session, org_id=ORG_A, site_id=SITE_A, anon_id=ANON_1,
        event_name="page_view", contact_id=None,
        occurred_at=datetime(2026, 11, 27, 9, 0, 0, tzinfo=timezone.utc),
    )
    link_on_auth_success(
        session, org_id=ORG_A, site_id=SITE_A, anon_id=ANON_1, contact_id=CONTACT_1
    )
    # 汇总层按关联归因：只读查询，不回填原始事件。
    assert resolve_contact_for_event(session, anon_id=ANON_1) == CONTACT_1
    rows = session.query(TrackRawEvent).all()
    assert len(rows) == 1
    assert rows[0].contact_id is None


def test_post_auth_events_filled_at_insert_not_by_update(session):
    link_on_auth_success(
        session, org_id=ORG_A, site_id=SITE_A, anon_id=ANON_1, contact_id=CONTACT_1
    )
    token_map = {"tok-1": CONTACT_1}
    row = ingest_event(
        session,
        org_id=ORG_A,
        site_id=SITE_A,
        event={
            "anon_id": ANON_1,
            "event_name": "page_view",
            "token": "tok-1",
            "occurred_at": datetime(2026, 11, 27, 10, 30, 0, tzinfo=timezone.utc),
            "payload": {"page": "虚构页面"},
        },
        token_to_contact=lambda tok: token_map.get(tok),
    )
    assert row.contact_id == CONTACT_1
    # 认证后事件在插入时一次填好；行数不变，无事后 UPDATE 补填。
    assert session.query(TrackRawEvent).count() == 1
    # 无 token 的事件仍为匿名，不借关联回填。
    anon_row = ingest_event(
        session,
        org_id=ORG_A,
        site_id=SITE_A,
        event={
            "anon_id": ANON_1,
            "event_name": "page_view",
            "token": None,
            "occurred_at": datetime(2026, 11, 27, 10, 31, 0, tzinfo=timezone.utc),
            "payload": {},
        },
        token_to_contact=lambda tok: token_map.get(tok),
    )
    assert anon_row.contact_id is None
    assert session.query(TrackRawEvent).count() == 2
