"""enable GLEIF source and Golden Copy version pins

Revision ID: 0007_gleif_golden_copy
Revises: 0006_discovery_and_observations
Create Date: 2026-12-29

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0007_gleif_golden_copy"
down_revision: Union[str, None] = "0006_discovery_and_observations"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "gleif_golden_copy_versions",
        sa.Column("id", sa.Uuid(), primary_key=True),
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
        sa.UniqueConstraint("checksum_sha256", name="uq_gleif_golden_copy_checksum"),
        sa.UniqueConstraint("version_label", name="uq_gleif_golden_copy_version_label"),
    )

    op.add_column(
        "discovery_runs",
        sa.Column("source_file_id", sa.Uuid(), nullable=True),
    )
    op.create_foreign_key(
        "fk_discovery_runs_source_file",
        "discovery_runs",
        "gleif_golden_copy_versions",
        ["source_file_id"],
        ["id"],
    )

    op.execute(
        """
        INSERT INTO data_sources (
            id, name, source_type, base_url, jurisdiction,
            terms_url, licence_reference, attribution_requirements, enabled
        ) VALUES (
            gen_random_uuid(), 'gleif', 'registry',
            'https://www.gleif.org', NULL,
            'https://www.gleif.org/en/meta/lei-data',
            'CC0',
            'LEI data published by GLEIF is available under CC0. CompanyPulse stores GLEIF as the source of legal-entity records.',
            true
        )
        """
    )


def downgrade() -> None:
    op.execute("DELETE FROM data_sources WHERE name = 'gleif'")
    op.drop_constraint(
        "fk_discovery_runs_source_file", "discovery_runs", type_="foreignkey"
    )
    op.drop_column("discovery_runs", "source_file_id")
    op.drop_table("gleif_golden_copy_versions")
