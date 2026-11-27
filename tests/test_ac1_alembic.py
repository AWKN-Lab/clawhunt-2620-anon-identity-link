"""AC1：alembic upgrade head 与 downgrade -1 均成功。

平台验收标准逐字：
1. auth_success 后生成关联记录（测试）
2. 冲突关联被记录且原关联不变（测试）
3. 原始事件表中的 contact_id 不被回填改写（测试）

本文件只验迁移往返（AC1 的“upgrade / downgrade”部分在
test_ac1_link.py 里另有业务断言）；三张表齐全是业务测试的前提。
"""

from sqlalchemy import create_engine, inspect

from tests.conftest import run_alembic


def test_upgrade_head_then_check_zero_drift(db_path):
    proc = run_alembic("upgrade", "head", db_path=db_path)
    assert proc.returncode == 0, f"upgrade head 失败：\n{proc.stdout}\n{proc.stderr}"

    current = run_alembic("current", db_path=db_path)
    assert current.returncode == 0
    assert "0001" in current.stdout, f"alembic current 未见 0001：\n{current.stdout}"

    check = run_alembic("check", db_path=db_path)
    assert check.returncode == 0, f"alembic check 失败：\n{check.stdout}\n{check.stderr}"
    assert "No new upgrade operations detected." in check.stdout, (
        f"alembic check 未报零漂移：\n{check.stdout}\n{check.stderr}"
    )

    engine = create_engine(f"sqlite:///{db_path}")
    tables = set(inspect(engine).get_table_names())
    engine.dispose()
    assert "track_identity_link" in tables
    assert "track_identity_conflict" in tables
    assert "track_raw_event" in tables
    assert "alembic_version" in tables


def test_downgrade_minus_1_removes_all_three_tables(db_path):
    run_alembic("upgrade", "head", db_path=db_path)
    proc = run_alembic("downgrade", "-1", db_path=db_path)
    assert proc.returncode == 0, f"downgrade -1 失败：\n{proc.stdout}\n{proc.stderr}"

    engine = create_engine(f"sqlite:///{db_path}")
    tables = set(inspect(engine).get_table_names())
    engine.dispose()
    # 三张表都是本次迁移创建的，downgrade 是 upgrade 的精确逆操作，
    # 所以三张表都消失。
    assert "track_identity_link" not in tables
    assert "track_identity_conflict" not in tables
    assert "track_raw_event" not in tables


def test_upgrade_downgrade_upgrade_roundtrip(db_path):
    proc = run_alembic("upgrade", "head", db_path=db_path)
    assert proc.returncode == 0, f"upgrade head 失败：\n{proc.stdout}\n{proc.stderr}"
    proc = run_alembic("downgrade", "-1", db_path=db_path)
    assert proc.returncode == 0, f"downgrade -1 失败：\n{proc.stdout}\n{proc.stderr}"
    proc = run_alembic("upgrade", "head", db_path=db_path)
    assert proc.returncode == 0, f"二次 upgrade head 失败：\n{proc.stdout}\n{proc.stderr}"
    check = run_alembic("check", db_path=db_path)
    assert check.returncode == 0
    assert "No new upgrade operations detected." in check.stdout
