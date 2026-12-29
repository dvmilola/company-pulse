"""GLEIF delta hashes, COPY staging support, trigram search indexes

Revision ID: 0009_slice_d_deltas
Revises: 0008_slice_c_sec_relationships
Create Date: 2026-12-29

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0009_slice_d_deltas"
down_revision: Union[str, None] = "0008_slice_c_sec_relationships"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "discovery_runs",
        sa.Column("prior_source_file_id", sa.Uuid(), nullable=True),
    )
    op.create_foreign_key(
        "fk_discovery_runs_prior_source_file",
        "discovery_runs",
        "gleif_golden_copy_versions",
        ["prior_source_file_id"],
        ["id"],
    )
    op.add_column(
        "discovery_candidates",
        sa.Column("payload_hash", sa.String(length=64), nullable=True),
    )

    op.create_table(
        "gleif_copy_lei_hashes",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "version_id",
            sa.Uuid(),
            sa.ForeignKey("gleif_golden_copy_versions.id"),
            nullable=False,
        ),
        sa.Column("lei", sa.String(length=32), nullable=False),
        sa.Column("payload_hash", sa.String(length=64), nullable=False),
        sa.UniqueConstraint("version_id", "lei", name="uq_gleif_copy_lei_hashes_version_lei"),
    )
    op.create_index(
        "ix_gleif_copy_lei_hashes_version_id",
        "gleif_copy_lei_hashes",
        ["version_id"],
    )

    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_companies_normalized_name_trgm "
        "ON companies USING gin (normalized_name gin_trgm_ops)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_companies_canonical_name_trgm "
        "ON companies USING gin (canonical_name gin_trgm_ops)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_company_aliases_normalized_trgm "
        "ON company_aliases USING gin (normalized_alias gin_trgm_ops)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_company_aliases_normalized_trgm")
    op.execute("DROP INDEX IF EXISTS ix_companies_canonical_name_trgm")
    op.execute("DROP INDEX IF EXISTS ix_companies_normalized_name_trgm")
    op.drop_index("ix_gleif_copy_lei_hashes_version_id", table_name="gleif_copy_lei_hashes")
    op.drop_table("gleif_copy_lei_hashes")
    op.drop_column("discovery_candidates", "payload_hash")
    op.drop_constraint(
        "fk_discovery_runs_prior_source_file", "discovery_runs", type_="foreignkey"
    )
    op.drop_column("discovery_runs", "prior_source_file_id")
