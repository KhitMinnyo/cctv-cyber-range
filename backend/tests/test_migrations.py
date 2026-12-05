from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.models import Base, Device
from app.seed import default_cameras


def test_initial_migration_adopts_existing_device_data(tmp_path, monkeypatch):
    database_path = tmp_path / "legacy.db"
    database_url = f"sqlite:///{database_path}"
    legacy_engine = create_engine(database_url)
    Base.metadata.create_all(legacy_engine)
    with Session(legacy_engine) as session:
        session.add_all(Device(**camera) for camera in default_cameras())
        session.commit()
    legacy_engine.dispose()

    monkeypatch.setenv("DATABASE_URL", database_url)
    config = Config(str(Path(__file__).parents[1] / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", database_url)
    command.upgrade(config, "head")

    check_engine = create_engine(database_url)
    with check_engine.connect() as connection:
        assert connection.execute(text("SELECT COUNT(*) FROM devices")).scalar_one() == 12
        assert connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "0001_initial_devices"
    with pytest.raises(RuntimeError, match="refusing to drop"):
        command.downgrade(config, "base")
    with check_engine.connect() as connection:
        assert connection.execute(text("SELECT COUNT(*) FROM devices")).scalar_one() == 12
    check_engine.dispose()
