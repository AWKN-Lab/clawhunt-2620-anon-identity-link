"""AC2：冲突关联被记录且原关联不变（测试）。

平台验收标准逐字：
2. 冲突关联被记录且原关联不变（测试）

任务描述逐字要点：一个 anon_id 只能关联一个联系人，已关联的 anon_id
再出现不同联系人时记录冲突，不覆盖原关联。
"""

from datetime import datetime, timezone

from src.identity_link import link_on_auth_success, resolve_contact_for_event
from src.models import TrackIdentityConflict, TrackIdentityLink
from tests.conftest import (
    ANON_1,
    CONTACT_1,
    CONTACT_2,
    CONTACT_3,
    ORG_A,
    SITE_A,
)


def _link(session, anon_id=ANON_1, contact_id=CONTACT_1):
    return link_on_auth_success(
        session, org_id=ORG_A, site_id=SITE_A, anon_id=anon_id,
        contact_id=contact_id, now=datetime(2026, 11, 27, 10, 0, 0, tzinfo=timezone.utc),
    )


def test_conflict_recorded_and_original_link_unchanged(session):
    link, created, _ = _link(session)
    assert created is True
    before_updated = link.updated_at

    same_link, created2, conflict = link_on_auth_success(
        session,
        org_id=ORG_A,
        site_id=SITE_A,
        anon_id=ANON_1,
        contact_id=CONTACT_2,
        now=datetime(2026, 11, 27, 10, 5, 0, tzinfo=timezone.utc),
    )
    assert created2 is False
    assert conflict is not None
    assert conflict.existing_contact_id == CONTACT_1
    assert conflict.attempted_contact_id == CONTACT_2
    assert conflict.anon_id == ANON_1
    assert session.query(TrackIdentityConflict).count() == 1

    # 原关联不变：联系人、关联时间、updated_at 一个字段都不改。
    session.refresh(link)
    assert link.contact_id == CONTACT_1
    # SQLite 读回为 naive，与传入值去 tz 后比对。
    assert link.linked_at == datetime(2026, 11, 27, 10, 0, 0)
    assert link.updated_at == before_updated
    assert same_link.id == link.id
    assert resolve_contact_for_event(session, anon_id=ANON_1) == CONTACT_1


def test_second_conflict_also_recorded_original_still_unchanged(session):
    _link(session)
    link_on_auth_success(
        session, org_id=ORG_A, site_id=SITE_A, anon_id=ANON_1, contact_id=CONTACT_2
    )
    _, _, conflict2 = link_on_auth_success(
        session, org_id=ORG_A, site_id=SITE_A, anon_id=ANON_1, contact_id=CONTACT_3
    )
    assert conflict2 is not None
    assert conflict2.attempted_contact_id == CONTACT_3
    assert session.query(TrackIdentityConflict).count() == 2
    assert session.query(TrackIdentityLink).count() == 1
    assert resolve_contact_for_event(session, anon_id=ANON_1) == CONTACT_1


def test_soft_deleted_link_can_link_again(session):
    link, _, _ = _link(session)
    link.deleted_at = datetime(2026, 11, 27, 12, 0, 0, tzinfo=timezone.utc)
    session.commit()

    new_link, created, conflict = link_on_auth_success(
        session, org_id=ORG_A, site_id=SITE_A, anon_id=ANON_1, contact_id=CONTACT_2
    )
    assert created is True
    assert conflict is None
    assert new_link.id != link.id
    assert new_link.contact_id == CONTACT_2
    assert session.query(TrackIdentityLink).filter(
        TrackIdentityLink.deleted_at.is_(None)
    ).count() == 1
    # 软删除的旧行仍在（只标记，不物理删除），原联系人未被改写。
    session.refresh(link)
    assert link.contact_id == CONTACT_1
    assert link.deleted_at is not None


def test_conflicts_queryable_per_anon_id(session):
    _link(session)
    link_on_auth_success(
        session, org_id=ORG_A, site_id=SITE_A, anon_id=ANON_1, contact_id=CONTACT_2
    )
    link_on_auth_success(
        session, org_id=ORG_A, site_id=SITE_A, anon_id=ANON_1, contact_id=CONTACT_3
    )
    rows = (
        session.query(TrackIdentityConflict)
        .filter(TrackIdentityConflict.anon_id == ANON_1)
        .order_by(TrackIdentityConflict.occurred_at)
        .all()
    )
    assert [r.attempted_contact_id for r in rows] == [CONTACT_2, CONTACT_3]
    assert all(r.existing_contact_id == CONTACT_1 for r in rows)
