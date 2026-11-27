#!/usr/bin/env python3
"""变异自证：把冲突分支改成“覆盖原关联”，AC2 断言必须变红。

- A 相：原逻辑跑全量 pytest，期望 exit 0。
- B 相：复制整仓到临时目录，只改复制仓里 src/identity_link.py 的
  冲突分支（不同联系人时直接覆盖 existing.contact_id、不写冲突行），
  用复制仓跑 tests/test_ac2_conflict.py，期望 exit != 0（原关联不变
  的断言会失败，因为原关联已被覆盖；冲突行缺失的断言也会失败）。
- C 相：原逻辑重跑全量 pytest，期望 exit 0。
- 全程不改仓库内的逻辑文件与迁移文件：前后各算一次 SHA256 并打印。
- 本脚本只打印结果；调用方把原始 stdout 存入 evidence/mutation-check-20261127.log。
"""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOGIC = os.path.join(ROOT, "src", "identity_link.py")
MIGRATION = os.path.join(
    ROOT, "migrations", "versions", "0001_create_track_identity_link.py"
)

MUTATED_BLOCK = """        conflict = TrackIdentityConflict(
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
        return existing, False, conflict"""

MUTANT_BLOCK = """        existing.contact_id = contact_id
        session.commit()
        return existing, False, None"""


def sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        h.update(f.read())
    return h.hexdigest()


def run(cmd: list[str], cwd: str) -> tuple[int, str]:
    proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    return proc.returncode, proc.stdout + proc.stderr


def main() -> int:
    logic_before = sha256(LOGIC)
    migration_before = sha256(MIGRATION)
    print(f"logic sha256 before: {logic_before}")
    print(f"migration sha256 before: {migration_before}")

    print("=== PHASE A: 原逻辑全量 pytest ===")
    code_a, out_a = run([sys.executable, "-m", "pytest", "-q"], cwd=ROOT)
    print(out_a, end="")
    print(f"PHASE A exit={code_a}")

    print("=== PHASE B: 变异逻辑（冲突时覆盖原关联）跑 test_ac2_conflict.py ===")
    code_b, out_b = -1, ""
    with tempfile.TemporaryDirectory(prefix="2620-mutation-") as tmp:
        copy_root = os.path.join(tmp, "repo")
        shutil.copytree(
            ROOT,
            copy_root,
            ignore=shutil.ignore_patterns(
                ".venv", ".git", "__pycache__", ".pytest_cache", "evidence"
            ),
        )
        mutated = os.path.join(copy_root, "src", "identity_link.py")
        with open(mutated, encoding="utf-8") as f:
            text = f.read()
        assert MUTATED_BLOCK in text, "变异目标行在复制仓里找不到，变异未生效"
        with open(mutated, "w", encoding="utf-8") as f:
            f.write(text.replace(MUTATED_BLOCK, MUTANT_BLOCK))
        code_b, out_b = run(
            [sys.executable, "-m", "pytest", "tests/test_ac2_conflict.py", "-q"],
            cwd=copy_root,
        )
        print(out_b, end="")
        print(f"PHASE B exit={code_b}")

    logic_after = sha256(LOGIC)
    migration_after = sha256(MIGRATION)
    print(f"logic sha256 after: {logic_after}")
    print(f"migration sha256 after: {migration_after}")
    print(f"logic unchanged: {logic_before == logic_after}")
    print(f"migration unchanged: {migration_before == migration_after}")

    print("=== PHASE C: 恢复原逻辑，全量 pytest ===")
    code_c, out_c = run([sys.executable, "-m", "pytest", "-q"], cwd=ROOT)
    print(out_c, end="")
    print(f"PHASE C exit={code_c}")

    ok = (
        code_a == 0
        and code_b != 0
        and code_c == 0
        and logic_before == logic_after
        and migration_before == migration_after
    )
    print(f"MUTATION CHECK: {'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
