"""SEC bulk files, parent LEI relationships, duplicate reason index

Revision ID: 0008_slice_c_sec_relationships
Revises: 0007_gleif_golden_copy
Create Date: 2026-12-29

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0008_slice_c_sec_relationships"
down_revision: Union[str, None] = "0007_gleif_golden_copy"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "bulk_source_files",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("source_name", sa.String(length=64), nullable=False),
        sa.Column("version_label", sa.String(length=255), nullable=False),
        sa.Column("source_url", sa.String(length=1000), nullable=True),
        sa.Column("checksum_sha256", sa.String(length=64), nullable=False),
        sa.Column("downloaded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("licence", sa.Text(), nullable=False),
        sa.Column("byte_size", sa.Integer(), nullable=False),
        sa.Column("local_path", sa.String(length=1000), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.UniqueConstraint(
            "source_name",
            "checksum_sha256",
            name="uq_bulk_source_files_source_checksum",
        ),
        sa.UniqueConstraint(
            "source_name",
            "version_label",
            name="uq_bulk_source_files_source_version",
        ),
    )
    op.create_index(
        "ix_bulk_source_files_source_name", "bulk_source_files", ["source_name"]
    )

    op.create_table(
        "company_relationships",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "company_id",
            sa.Uuid(),
            sa.ForeignKey("companies.id"),
            nullable=False,
        ),
        sa.Column(
            "related_company_id",
            sa.Uuid(),
            sa.ForeignKey("companies.id"),
            nullable=True,
        ),
        sa.Column("related_lei", sa.String(length=32), nullable=False),
        sa.Column("relationship_type", sa.String(length=64), nullable=False),
        sa.Column(
            "observation_id",
            sa.Uuid(),
            sa.ForeignKey("company_source_observations.id"),
            nullable=False,
        ),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "company_id",
            "relationship_type",
            "related_lei",
            "observation_id",
            name="uq_company_relationships_obs",
        ),
    )
    op.create_index(
        "ix_company_relationships_company_id",
        "company_relationships",
        ["company_id"],
    )
    op.create_index(
        "ix_company_relationships_related_lei",
        "company_relationships",
        ["related_lei"],
    )

    op.create_index(
        "ix_duplicate_candidates_reason", "duplicate_candidates", ["reason"]
    )

    op.execute(
        """
        INSERT INTO data_sources (
            id, name, source_type, base_url, jurisdiction,
            terms_url, licence_reference, attribution_requirements, enabled
        ) VALUES (
            gen_random_uuid(), 'sec_edgar', 'registry',
            'https://www.sec.gov', 'US',
            'https://www.sec.gov/os/accessing-edgar-data',
            'US government work, public domain',
            'SEC EDGAR company submissions. CompanyPulse stores issuers as operating companies. This is not a census of US companies.',
            true
        )
        """
    )


def downgrade() -> None:
    op.execute("DELETE FROM data_sources WHERE name = 'sec_edgar'")
    op.drop_index("ix_duplicate_candidates_reason", table_name="duplicate_candidates")
    op.drop_index("ix_company_relationships_related_lei", table_name="company_relationships")
    op.drop_index("ix_company_relationships_company_id", table_name="company_relationships")
    op.drop_table("company_relationships")
    op.drop_index("ix_bulk_source_files_source_name", table_name="bulk_source_files")
    op.drop_table("bulk_source_files")
