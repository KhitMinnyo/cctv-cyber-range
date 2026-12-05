import os
import shutil
import tempfile
from pathlib import Path


_TEST_DATA = Path(tempfile.mkdtemp(prefix="cctv-range-tests-"))
os.environ["DATABASE_URL"] = f"sqlite:///{_TEST_DATA / 'test.db'}"


def pytest_sessionfinish(session, exitstatus):
    try:
        from app.database import engine

        engine.dispose()
    finally:
        shutil.rmtree(_TEST_DATA, ignore_errors=True)
