"""Subestaciones, puntos de conexión e histórico de capacidad.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-28
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from geoalchemy2 import Geometry

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint(op.f("ck_sources_scraper_type"), "sources", type_="check")
    op.create_check_constraint(
        op.f("ck_sources_scraper_type"), "sources", "scraper_type IN ('api', 'html', 'pdf', 'file')"
    )

    op.create_table(
        "substations",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("operator_code", sa.String(length=16), nullable=False),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("province", sa.String(length=100), nullable=True),
        sa.Column("municipality", sa.String(length=100), nullable=True),
        sa.Column("transport_node", sa.String(length=100), nullable=True),
        sa.Column(
            "location",
            Geometry(geometry_type="POINT", srid=4326, spatial_index=False),
            nullable=False,
        ),
        sa.Column("is_sample", sa.Boolean(), server_default="false", nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_substations")),
        sa.UniqueConstraint("operator_code", "code", name="uq_substations_operator_code"),
    )
    op.create_index(
        "ix_substations_location", "substations", ["location"], postgresql_using="gist"
    )

    op.create_table(
        "grid_nodes",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("substation_id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=True),
        sa.Column("voltage_kv", sa.Numeric(precision=7, scale=2), nullable=False),
        sa.Column("is_sample", sa.Boolean(), server_default="false", nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["substation_id"],
            ["substations.id"],
            name=op.f("fk_grid_nodes_substation_id_substations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_grid_nodes")),
        sa.UniqueConstraint("substation_id", "code", name="uq_grid_nodes_substation_code"),
    )

    op.create_table(
        "capacity_snapshots",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("node_id", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("published_on", sa.Date(), nullable=False),
        sa.Column("available_mw", sa.Numeric(precision=10, scale=3), nullable=False),
        sa.Column("occupied_mw", sa.Numeric(precision=10, scale=3), nullable=True),
        sa.Column("pending_mw", sa.Numeric(precision=10, scale=3), nullable=True),
        sa.Column("regulatory_reserved", sa.Boolean(), nullable=False),
        sa.Column("scc_limited", sa.Boolean(), nullable=True),
        sa.Column("zero_star", sa.Boolean(), nullable=False),
        sa.Column("positions_occupied", sa.Integer(), nullable=True),
        sa.Column("positions_free", sa.Integer(), nullable=True),
        sa.Column("comments", sa.Text(), nullable=True),
        sa.Column("source_url", sa.Text(), nullable=False),
        sa.Column("run_id", sa.Integer(), nullable=True),
        sa.Column("is_sample", sa.Boolean(), server_default="false", nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "kind IN ('generation', 'demand')", name=op.f("ck_capacity_snapshots_kind")
        ),
        sa.CheckConstraint(
            "available_mw >= 0", name=op.f("ck_capacity_snapshots_available_mw_non_negative")
        ),
        sa.ForeignKeyConstraint(
            ["node_id"],
            ["grid_nodes.id"],
            name=op.f("fk_capacity_snapshots_node_id_grid_nodes"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["scraper_runs.id"],
            name=op.f("fk_capacity_snapshots_run_id_scraper_runs"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_capacity_snapshots")),
        sa.UniqueConstraint(
            "node_id", "kind", "published_on", name="uq_capacity_snapshots_node_kind_date"
        ),
    )
    op.create_index(
        "ix_capacity_snapshots_published_on", "capacity_snapshots", ["published_on"]
    )


def downgrade() -> None:
    op.drop_index("ix_capacity_snapshots_published_on", table_name="capacity_snapshots")
    op.drop_table("capacity_snapshots")
    op.drop_table("grid_nodes")
    op.drop_index("ix_substations_location", table_name="substations")
    op.drop_table("substations")
    # Las fuentes de tipo "file" (capacidad) pierden sus tablas en este mismo paso.
    op.execute("DELETE FROM sources WHERE scraper_type = 'file'")
    op.drop_constraint(op.f("ck_sources_scraper_type"), "sources", type_="check")
    op.create_check_constraint(
        op.f("ck_sources_scraper_type"), "sources", "scraper_type IN ('api', 'html', 'pdf')"
    )
