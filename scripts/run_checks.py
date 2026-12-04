"""跑全部用例，并把真实命令、用例名、通过数与退出码写入证据日志。

用法：
    python scripts/run_checks.py

需要环境变量 TEST_DATABASE_URL 指向真实 PostgreSQL 16 测试库。
产出 docs/checks/unit.log。
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
CHECK_DIR = REPO_ROOT / "docs" / "checks"
CASE_PATTERN = re.compile(r"tests[\\/].*(PASSED|FAILED|ERROR|SKIPPED)")


def run_pytest() -> tuple[int, str]:
    """跑 pytest -v，返回退出码与合并输出。"""
    command = [sys.executable, "-m", "pytest", "-v", "tests"]
    completed = subprocess.run(
        command,
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return completed.returncode, completed.stdout + completed.stderr


def write_unit_log(exit_code: int, output: str) -> None:
    """写 docs/checks/unit.log。"""
    CHECK_DIR.mkdir(parents=True, exist_ok=True)
    cases = [line.rstrip() for line in output.splitlines() if CASE_PATTERN.search(line)]
    passed = sum(1 for line in cases if "PASSED" in line)
    failed = sum(1 for line in cases if "FAILED" in line or "ERROR" in line)
    summary = [
        line.strip()
        for line in output.splitlines()
        if re.search(r"\d+ (passed|failed|error)", line)
    ]
    lines = [
        "command: python -m pytest -v tests",
        f"python: {sys.version.split()[0]}",
        f"tests_collected: {len(cases)}",
        f"passed: {passed}",
        f"failed: {failed}",
        f"exit_code: {exit_code}",
    ]
    if summary:
        lines.append(f"summary: {summary[-1]}")
    lines.append("--- test cases ---")
    lines.extend(cases)
    lines.append("--- pytest output tail ---")
    lines.extend(output.splitlines()[-12:])
    (CHECK_DIR / "unit.log").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    """入口。"""
    if not os.environ.get("TEST_DATABASE_URL", "").strip():
        sys.stderr.write("TEST_DATABASE_URL 未设置：本工程用例要求真实 PostgreSQL 16\n")
        return 2
    exit_code, output = run_pytest()
    write_unit_log(exit_code, output)
    tail = "\n".join(output.splitlines()[-14:])
    sys.stdout.buffer.write(tail.encode("utf-8", errors="replace"))
    sys.stdout.buffer.write(f"\nexit_code={exit_code}\n".encode("utf-8"))
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
