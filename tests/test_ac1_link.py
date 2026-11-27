"""AC1：auth_success 后生成关联记录（测试）。

平台验收标准逐字：
1. auth_success 后生成关联记录（测试）

任务描述逐字要点：服务端建 track_identity_link（anon_id、contact_id、
linked_at、source），收到 auth_success 事件时写入关联；SDK 首次启动
生成 anon_id（UUID v4）并保存在本地；会员认证成功后 SDK 调用 setUser，
之后的事件由服务端按 token 填写 contact_id。
"""

from datetime import datetime, timezone

from src.identity_link import (
    handle_auth_success,
    ingest_event,
    link_on_auth_success,
    resolve_contact_for_event,
)
from src.models import TrackIdentityLink, TrackRawEvent
from tests.conftest import ANON_1, ANON_2, CONTACT_1, CONTACT_2, ORG_A, SITE_A


def test_auth_success_creates_link_row(session):
    now = datetime(2026, 11, 27, 10, 0, 0, tzinfo=timezone.utc)
    link, created, conflict = link_on_auth_success(
        session,
        org_id=ORG_A,
        site_id=SITE_A,
        anon_id=ANON_1,
        contact_id=CONTACT_1,
        source="auth_success",
        now=now,
    )
    assert created is True
    assert conflict is None
    assert link.anon_id == ANON_1
    assert link.contact_id == CONTACT_1
    # SQLite 读回 DateTime(timezone=True) 为 naive，与传入值去 tz 后比对。
    assert link.linked_at == now.replace(tzinfo=None)
    assert link.source == "auth_success"
    rows = session.query(TrackIdentityLink).all()
    assert len(rows) == 1


def test_repeat_same_contact_is_idempotent(session):
    now = datetime(2026, 11, 27, 10, 0, 0, tzinfo=timezone.utc)
    link1, created1, _ = link_on_auth_success(
        session, org_id=ORG_A, site_id=SITE_A, anon_id=ANON_1,
        contact_id=CONTACT_1, now=now,
    )
    assert created1 is True
    link2, created2, conflict2 = link_on_auth_success(
        session, org_id=ORG_A, site_id=SITE_A, anon_id=ANON_1,
        contact_id=CONTACT_1, now=datetime(2026, 11, 27, 11, 0, 0, tzinfo=timezone.utc),
    )
    assert created2 is False
    assert conflict2 is None
    assert link2.id == link1.id
    assert link2.linked_at == now.replace(tzinfo=None)  # 重复同一联系人不改 linked_at
    assert session.query(TrackIdentityLink).count() == 1


def test_handle_auth_success_writes_link_and_raw_event(session):
    link, created, conflict = handle_auth_success(
        session,
        org_id=ORG_A,
        site_id=SITE_A,
        event={
            "anon_id": ANON_1,
            "contact_id": CONTACT_1,
            "source": "auth_success",
            "occurred_at": datetime(2026, 11, 27, 10, 0, 0, tzinfo=timezone.utc),
        },
    )
    assert created is True
    assert conflict is None
    assert link.source == "auth_success"
    raw = session.query(TrackRawEvent).all()
    assert len(raw) == 1
    assert raw[0].event_name == "auth_success"
    assert raw[0].anon_id == ANON_1
    assert raw[0].contact_id == CONTACT_1


def test_two_anon_ids_link_independently(session):
    link_on_auth_success(
        session, org_id=ORG_A, site_id=SITE_A, anon_id=ANON_1, contact_id=CONTACT_1
    )
    link_on_auth_success(
        session, org_id=ORG_A, site_id=SITE_A, anon_id=ANON_2, contact_id=CONTACT_2
    )
    assert session.query(TrackIdentityLink).count() == 2
    assert resolve_contact_for_event(session, anon_id=ANON_1) == CONTACT_1
    assert resolve_contact_for_event(session, anon_id=ANON_2) == CONTACT_2


def test_sdk_end_to_end_set_user_then_ingest(session, tmp_path):
    """SDK 端到端：首次启动生成 anon_id 并本地保存；setUser 后服务端写
    关联；之后的事件由服务端按 token 填写 contact_id。"""
    from sdk.anon_sdk import AnonSdk

    storage = str(tmp_path / "sdk-storage.json")
    sdk = AnonSdk(storage)
    anon_id = sdk.get_or_create_anon_id()
    # 同一本地存储再建一个 SDK 实例，anon_id 必须复用（保存在本地）。
    assert AnonSdk(storage).get_or_create_anon_id() == anon_id

    event = sdk.set_user(str(CONTACT_1), token="tok-1")
    assert event["source"] == "setUser"
    link, created, conflict = handle_auth_success(
        session, org_id=ORG_A, site_id=SITE_A, event=event
    )
    assert created is True
    assert conflict is None
    assert str(link.anon_id) == anon_id
    assert link.source == "setUser"

    token_map = {"tok-1": CONTACT_1}
    row = ingest_event(
        session,
        org_id=ORG_A,
        site_id=SITE_A,
        event=sdk.track("page_view", {"page": "虚构页面"}),
        token_to_contact=lambda tok: token_map.get(tok),
    )
    assert row.contact_id == CONTACT_1
    assert row.anon_id == link.anon_id
