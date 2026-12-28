"""aliases, products, technologies, duplicates, and ingestion cursors

Revision ID: 0004_data_foundation
Revises: 0003_company_schema
Create Date: 2026-12-28

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004_data_foundation"
down_revision: Union[str, None] = "0003_company_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "company_aliases",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("company_id", sa.Uuid(), sa.ForeignKey("companies.id"), nullable=False),
        sa.Column("alias", sa.String(length=500), nullable=False),
        sa.Column("normalized_alias", sa.String(length=500), nullable=False),
        sa.Column(
            "source_record_id",
            sa.Uuid(),
            sa.ForeignKey("company_source_records.id"),
            nullable=True,
        ),
    )
    op.create_index("ix_company_aliases_company_id", "company_aliases", ["company_id"])
    op.create_index(
        "ix_company_aliases_normalized_alias", "company_aliases", ["normalized_alias"]
    )
    op.create_index(
        "uq_company_aliases_company_normalized",
        "company_aliases",
        ["company_id", "normalized_alias"],
        unique=True,
    )

    op.create_table(
        "company_products",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("company_id", sa.Uuid(), sa.ForeignKey("companies.id"), nullable=False),
        sa.Column("product_name", sa.String(length=255), nullable=False),
        sa.Column(
            "source_record_id",
            sa.Uuid(),
            sa.ForeignKey("company_source_records.id"),
            nullable=True,
        ),
        sa.Column("assignment_method", sa.String(length=32), nullable=False),
    )
    op.create_index("ix_company_products_company_id", "company_products", ["company_id"])
    op.create_index("ix_company_products_product_name", "company_products", ["product_name"])

    op.create_table(
        "company_technologies",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("company_id", sa.Uuid(), sa.ForeignKey("companies.id"), nullable=False),
        sa.Column("technology_name", sa.String(length=255), nullable=False),
        sa.Column(
            "source_record_id",
            sa.Uuid(),
            sa.ForeignKey("company_source_records.id"),
            nullable=True,
        ),
        sa.Column("assignment_method", sa.String(length=32), nullable=False),
    )
    op.create_index(
        "ix_company_technologies_company_id", "company_technologies", ["company_id"]
    )
    op.create_index(
        "ix_company_technologies_technology_name",
        "company_technologies",
        ["technology_name"],
    )

    op.create_table(
        "duplicate_candidates",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "left_company_id", sa.Uuid(), sa.ForeignKey("companies.id"), nullable=False
        ),
        sa.Column(
            "right_company_id", sa.Uuid(), sa.ForeignKey("companies.id"), nullable=False
        ),
        sa.Column("reason", sa.String(length=64), nullable=False),
        sa.Column("evidence", postgresql.JSONB(), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="pending"),
        sa.Column("reviewed_by_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_duplicate_candidates_status", "duplicate_candidates", ["status"]
    )
    op.create_index(
        "uq_duplicate_candidates_pair_reason",
        "duplicate_candidates",
        ["left_company_id", "right_company_id", "reason"],
        unique=True,
    )

    op.create_table(
        "ingestion_cursors",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("source_name", sa.String(length=64), nullable=False),
        sa.Column("cursor_key", sa.String(length=64), nullable=False),
        sa.Column("cursor_value", sa.String(length=255), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index(
        "uq_ingestion_cursors_source_key",
        "ingestion_cursors",
        ["source_name", "cursor_key"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index("uq_ingestion_cursors_source_key", table_name="ingestion_cursors")
    op.drop_table("ingestion_cursors")
    op.drop_index("uq_duplicate_candidates_pair_reason", table_name="duplicate_candidates")
    op.drop_index("ix_duplicate_candidates_status", table_name="duplicate_candidates")
    op.drop_table("duplicate_candidates")
    op.drop_index(
        "ix_company_technologies_technology_name", table_name="company_technologies"
    )
    op.drop_index("ix_company_technologies_company_id", table_name="company_technologies")
    op.drop_table("company_technologies")
    op.drop_index("ix_company_products_product_name", table_name="company_products")
    op.drop_index("ix_company_products_company_id", table_name="company_products")
    op.drop_table("company_products")
    op.drop_index("uq_company_aliases_company_normalized", table_name="company_aliases")
    op.drop_index("ix_company_aliases_normalized_alias", table_name="company_aliases")
    op.drop_index("ix_company_aliases_company_id", table_name="company_aliases")
    op.drop_table("company_aliases")
