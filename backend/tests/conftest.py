import os
import shutil
import tempfile
from pathlib import Path


# Pytest's pythonpath setting covers this process; integration services launched
# with sys.executable also need the optional project-local dependencies.
_LOCAL_DEPS = Path(__file__).resolve().parents[2] / ".test-deps"
if _LOCAL_DEPS.is_dir():
    os.environ["PYTHONPATH"] = os.pathsep.join(
        [str(_LOCAL_DEPS)] + ([os.environ["PYTHONPATH"]] if os.environ.get("PYTHONPATH") else [])
    )

_TEST_DATA = Path(tempfile.mkdtemp(prefix="cctv-range-tests-"))
os.environ["DATABASE_URL"] = f"sqlite:///{_TEST_DATA / 'test.db'}"


def pytest_sessionfinish(session, exitstatus):
    try:
        from app.database import engine

        engine.dispose()
    finally:
        shutil.rmtree(_TEST_DATA, ignore_errors=True)
