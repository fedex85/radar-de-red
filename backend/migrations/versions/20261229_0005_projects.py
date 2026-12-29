"""Proyectos y las publicaciones de cada uno.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-29
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from geoalchemy2 import Geometry

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

STAGES = (
    "'informacion_publica', 'autorizacion_administrativa_previa', "
    "'autorizacion_construccion', 'declaracion_utilidad_publica', 'evaluacion_ambiental', "
    "'concurso_capacidad', 'otro_energia', 'no_relevante'"
)
TECHNOLOGIES = (
    "'fotovoltaica', 'eolica', 'almacenamiento', 'hibrida', 'hidrogeno', "
    "'linea_subestacion', 'otra'"
)


def upgrade() -> None:
    op.create_table(
        "projects",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("case_number", sa.String(length=64), nullable=True),
        sa.Column("case_key", sa.String(length=200), nullable=True),
        sa.Column("promoter", sa.String(length=255), nullable=True),
        sa.Column("technology", sa.String(length=32), nullable=True),
        sa.Column("capacity_mw", sa.Numeric(precision=10, scale=3), nullable=True),
        sa.Column("municipality", sa.String(length=100), nullable=True),
        sa.Column("province", sa.String(length=100), nullable=True),
        sa.Column("location", Geometry("POINT", srid=4326, spatial_index=False), nullable=True),
        sa.Column("stage", sa.String(length=64), nullable=False),
        sa.Column("first_published_on", sa.Date(), nullable=False),
        sa.Column("last_published_on", sa.Date(), nullable=False),
        sa.Column("is_sample", sa.Boolean(), server_default="false", nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(f"stage IN ({STAGES})", name=op.f("ck_projects_stage")),
        sa.CheckConstraint(f"technology IN ({TECHNOLOGIES})", name=op.f("ck_projects_technology")),
        sa.CheckConstraint("capacity_mw > 0", name=op.f("ck_projects_capacity_mw_positive")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_projects")),
        sa.UniqueConstraint("case_key", "is_sample", name="uq_projects_case_key_sample"),
    )
    op.create_index("ix_projects_last_published_on", "projects", ["last_published_on"])
    op.create_index("ix_projects_location", "projects", ["location"], postgresql_using="gist")
    op.create_table(
        "project_events",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("project_id", sa.Integer(), nullable=False),
        sa.Column("bulletin_id", sa.Integer(), nullable=False),
        sa.Column("match_method", sa.String(length=16), nullable=False),
        sa.Column("match_score", sa.Numeric(precision=4, scale=3), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "match_method IN ('new', 'case_number', 'name')",
            name=op.f("ck_project_events_match_method"),
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name=op.f("fk_project_events_project_id_projects"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["bulletin_id"],
            ["bulletins.id"],
            name=op.f("fk_project_events_bulletin_id_bulletins"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_project_events")),
        sa.UniqueConstraint("bulletin_id", name=op.f("uq_project_events_bulletin_id")),
    )
    op.create_index("ix_project_events_project_id", "project_events", ["project_id"])


def downgrade() -> None:
    op.drop_table("project_events")
    op.drop_table("projects")
