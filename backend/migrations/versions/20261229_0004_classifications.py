"""Clasificaciones de publicaciones con IA.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-29
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CATEGORIES = (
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
        "classifications",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("bulletin_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("category", sa.String(length=64), nullable=True),
        sa.Column("technology", sa.String(length=32), nullable=True),
        sa.Column("model_confidence", sa.Numeric(precision=4, scale=3), nullable=True),
        sa.Column("calibrated_confidence", sa.Numeric(precision=4, scale=3), nullable=True),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("entities", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("needs_review", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("human_reviewed", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("model", sa.String(length=128), nullable=False),
        sa.Column("prompt_version", sa.String(length=32), nullable=False),
        sa.Column("input_chars", sa.Integer(), nullable=False),
        sa.Column("input_hash", sa.String(length=64), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("latency_ms", sa.Integer(), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("status IN ('ok', 'failed')", name=op.f("ck_classifications_status")),
        sa.CheckConstraint(f"category IN ({CATEGORIES})", name=op.f("ck_classifications_category")),
        sa.CheckConstraint(
            f"technology IN ({TECHNOLOGIES})", name=op.f("ck_classifications_technology")
        ),
        sa.CheckConstraint(
            "model_confidence IS NULL OR model_confidence BETWEEN 0 AND 1",
            name=op.f("ck_classifications_model_confidence_range"),
        ),
        sa.CheckConstraint(
            "calibrated_confidence IS NULL OR calibrated_confidence BETWEEN 0 AND 1",
            name=op.f("ck_classifications_calibrated_confidence_range"),
        ),
        sa.CheckConstraint(
            "status <> 'ok' OR (category IS NOT NULL AND technology IS NOT NULL "
            "AND model_confidence IS NOT NULL)",
            name=op.f("ck_classifications_ok_is_complete"),
        ),
        sa.ForeignKeyConstraint(
            ["bulletin_id"],
            ["bulletins.id"],
            name=op.f("fk_classifications_bulletin_id_bulletins"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_classifications")),
    )
    op.create_index(
        "ix_classifications_bulletin_created", "classifications", ["bulletin_id", "created_at"]
    )


def downgrade() -> None:
    op.drop_index("ix_classifications_bulletin_created", table_name="classifications")
    op.drop_table("classifications")
