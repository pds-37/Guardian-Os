import os
import subprocess
import sys


def test_fresh_database_migration_is_idempotent(tmp_path):
    env = {**os.environ, "DATABASE_URL": "sqlite+aiosqlite:///" + (tmp_path / "fresh.db").as_posix()}
    for _ in range(2):
        result = subprocess.run(
            [sys.executable, "-m", "app.cli", "init-db"], env=env, capture_output=True, text=True
        )
        assert result.returncode == 0, result.stderr
    result = subprocess.run(
        [sys.executable, "-m", "app.cli", "seed-demo"], env=env, capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "check"], env=env, capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr
