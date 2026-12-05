from alembic import op
import sqlalchemy as sa

revision = "0001_initial_devices"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())
    if "devices" not in tables:
        op.create_table(
            "devices",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("device_id", sa.String(length=32), nullable=False),
            sa.Column("name", sa.String(length=80), nullable=False),
            sa.Column("manufacturer", sa.String(length=80), nullable=False),
            sa.Column("model", sa.String(length=80), nullable=False),
            sa.Column("firmware", sa.String(length=40), nullable=False),
            sa.Column("ip_address", sa.String(length=45), nullable=False),
            sa.Column("mac_address", sa.String(length=17), nullable=False),
            sa.Column("vlan", sa.Integer(), nullable=False),
            sa.Column("location", sa.String(length=100), nullable=False),
            sa.Column("profile", sa.String(length=20), nullable=False),
            sa.Column("status", sa.String(length=20), nullable=False),
            sa.Column("recording", sa.Boolean(), nullable=False),
            sa.Column("motion", sa.Boolean(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("device_id"),
            sa.UniqueConstraint("ip_address"),
            sa.UniqueConstraint("mac_address"),
        )
        indexes = set()
    else:
        columns = {column["name"] for column in inspector.get_columns("devices")}
        required = {"id", "device_id", "name", "manufacturer", "model", "firmware", "ip_address", "mac_address", "vlan", "location", "profile", "status", "recording", "motion", "created_at"}
        missing = required - columns
        if missing:
            raise RuntimeError(f"Existing devices table is missing columns: {', '.join(sorted(missing))}")
        indexes = {index["name"] for index in inspector.get_indexes("devices")}

    if "ix_devices_device_id" not in indexes:
        op.create_index("ix_devices_device_id", "devices", ["device_id"])
    if "ix_devices_vlan" not in indexes:
        op.create_index("ix_devices_vlan", "devices", ["vlan"])


def downgrade():
    raise RuntimeError("The baseline may have adopted user camera data; refusing to drop the devices table")
