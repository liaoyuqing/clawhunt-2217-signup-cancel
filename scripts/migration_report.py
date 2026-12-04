"""在真实 PostgreSQL 16 上执行 Alembic 升级/降级，并生成迁移证据。

用法：
    python scripts/migration_report.py

环境变量：DATABASE_URL（必填）、DB_SCHEMA（默认 clawhunt_2217_migration）。
产出 docs/checks/migration.log。
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from sqlalchemy import create_engine, text

REPO_ROOT = Path(__file__).resolve().parents[1]
CHECK_DIR = REPO_ROOT / "docs" / "checks"
DEFAULT_SCHEMA = "clawhunt_2217_migration"
TABLES = ("events", "event_signups", "event_tickets", "domain_events")


def run_alembic(action: str, env: dict) -> tuple[int, str]:
    """执行 alembic 子命令。"""
    completed = subprocess.run(
        [sys.executable, "-m", "alembic", action, "head" if action == "upgrade" else "base"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
    )
    return completed.returncode, (completed.stdout + completed.stderr).strip()


def main() -> int:
    """入口。"""
    database_url = os.environ.get("DATABASE_URL", "").strip()
    if not database_url:
        sys.stderr.write("DATABASE_URL 未设置\n")
        return 2
    schema = os.environ.get("DB_SCHEMA", "").strip() or DEFAULT_SCHEMA
    env = dict(os.environ)
    env["DATABASE_URL"] = database_url
    env["DB_SCHEMA"] = schema
    # 让子进程用 UTF-8 输出，避免迁移说明里的中文在控制台代码页下变成替换符。
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"

    engine = create_engine(database_url, future=True)
    lines: list[str] = [
        "command: python -m alembic upgrade head",
        "command: python -m alembic downgrade base",
        f"schema: {schema}",
    ]
    exit_code = 0
    with engine.connect() as connection:
        lines.append("server_version: " + str(connection.scalar(text("show server_version"))))
        lines.append(
            "vector_extension_installed: "
            + str(
                connection.scalar(
                    text("select extversion from pg_extension where extname = 'vector'")
                )
            )
        )
        lines.append(
            "vector_extension_available: "
            + str(
                connection.scalar(
                    text(
                        "select default_version from pg_available_extensions "
                        "where name = 'vector'"
                    )
                )
            )
        )

    upgrade_code, upgrade_output = run_alembic("upgrade", env)
    lines.append(f"upgrade_exit_code: {upgrade_code}")
    lines.extend("upgrade: " + line for line in upgrade_output.splitlines()[-6:])
    exit_code = exit_code or upgrade_code

    with engine.connect() as connection:
        revision = connection.scalar(
            text(f'select version_num from "{schema}".alembic_version')
        )
        lines.append(f"alembic_version_after_upgrade: {revision}")
        rows = connection.execute(
            text(
                "select table_name, column_name, data_type "
                "from information_schema.columns "
                "where table_schema = :schema order by table_name, ordinal_position"
            ),
            {"schema": schema},
        ).fetchall()
        current = None
        for table_name, column_name, data_type in rows:
            if table_name != current:
                lines.append(f"table: {table_name}")
                current = table_name
            lines.append(f"  column: {column_name} {data_type}")
        indexes = connection.execute(
            text(
                "select tablename, indexname, indexdef from pg_indexes "
                "where schemaname = :schema order by tablename, indexname"
            ),
            {"schema": schema},
        ).fetchall()
        for tablename, indexname, indexdef in indexes:
            lines.append(f"index: {tablename}.{indexname} {indexdef}")

    downgrade_code, downgrade_output = run_alembic("downgrade", env)
    lines.append(f"downgrade_exit_code: {downgrade_code}")
    lines.extend("downgrade: " + line for line in downgrade_output.splitlines()[-6:])
    exit_code = exit_code or downgrade_code

    with engine.connect() as connection:
        remaining = connection.execute(
            text(
                "select count(*) from information_schema.tables "
                "where table_schema = :schema and table_name = any(:tables)"
            ),
            {"schema": schema, "tables": list(TABLES)},
        ).scalar()
        lines.append(f"tables_after_downgrade: {remaining}")

    second_code, second_output = run_alembic("upgrade", env)
    lines.append(f"reupgrade_exit_code: {second_code}")
    lines.extend("reupgrade: " + line for line in second_output.splitlines()[-6:])
    exit_code = exit_code or second_code

    CHECK_DIR.mkdir(parents=True, exist_ok=True)
    (CHECK_DIR / "migration.log").write_text("\n".join(lines) + "\n", encoding="utf-8")
    engine.dispose()
    sys.stdout.buffer.write(("\n".join(lines[-12:]) + f"\nexit_code={exit_code}\n").encode("utf-8"))
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
