"""discovery runs, source observations, field facts, entity type

Revision ID: 0006_discovery_and_observations
Revises: 0005_enable_github_ch
Create Date: 2026-12-29

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0006_discovery_and_observations"
down_revision: Union[str, None] = "0005_enable_github_ch"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "companies",
        sa.Column(
            "entity_type",
            sa.String(length=64),
            nullable=False,
            server_default="unknown",
        ),
    )
    op.create_index("ix_companies_entity_type", "companies", ["entity_type"])
    op.create_index(
        "ix_companies_entity_type_country",
        "companies",
        ["entity_type", "country_code"],
    )
    op.create_check_constraint(
        "ck_companies_entity_type",
        "companies",
        "entity_type IN ('legal_entity', 'operating_company', 'technology_organisation', 'unknown')",
    )

    op.create_table(
        "company_source_observations",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("source_record_id", sa.Uuid(), nullable=False),
        sa.Column("source_version", sa.String(length=255), nullable=True),
        sa.Column("payload_hash", sa.String(length=64), nullable=False),
        sa.Column(
            "observed_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("raw_payload", postgresql.JSONB(), nullable=False),
        sa.Column("normalized_payload", postgresql.JSONB(), nullable=True),
        sa.Column("ingestion_job_id", sa.Uuid(), nullable=True),
        sa.ForeignKeyConstraint(
            ["source_record_id"], ["company_source_records.id"]
        ),
        sa.ForeignKeyConstraint(["ingestion_job_id"], ["ingestion_jobs.id"]),
        sa.UniqueConstraint(
            "source_record_id",
            "payload_hash",
            name="uq_source_observations_record_hash",
        ),
    )
    op.create_index(
        "ix_company_source_observations_source_record_id",
        "company_source_observations",
        ["source_record_id"],
    )
    op.create_index(
        "ix_company_source_observations_payload_hash",
        "company_source_observations",
        ["payload_hash"],
    )
    op.create_index(
        "ix_company_source_observations_ingestion_job_id",
        "company_source_observations",
        ["ingestion_job_id"],
    )

    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto")
    op.execute(
        """
        INSERT INTO company_source_observations (
            id,
            source_record_id,
            source_version,
            payload_hash,
            observed_at,
            raw_payload,
            normalized_payload,
            ingestion_job_id
        )
        SELECT
            gen_random_uuid(),
            id,
            NULL,
            payload_hash,
            collected_at,
            raw_payload,
            normalized_payload,
            ingestion_job_id
        FROM company_source_records
        """
    )

    op.add_column(
        "company_source_records",
        sa.Column("latest_observation_id", sa.Uuid(), nullable=True),
    )
    op.execute(
        """
        UPDATE company_source_records AS records
        SET latest_observation_id = observations.id
        FROM company_source_observations AS observations
        WHERE observations.source_record_id = records.id
        """
    )
    op.create_foreign_key(
        "fk_source_records_latest_observation",
        "company_source_records",
        "company_source_observations",
        ["latest_observation_id"],
        ["id"],
    )

    op.create_table(
        "company_field_facts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("field_name", sa.String(length=64), nullable=False),
        sa.Column("value", sa.String(length=2000), nullable=False),
        sa.Column("observation_id", sa.Uuid(), nullable=False),
        sa.Column("conflict_status", sa.String(length=32), nullable=False),
        sa.Column(
            "observed_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"]),
        sa.ForeignKeyConstraint(
            ["observation_id"], ["company_source_observations.id"]
        ),
        sa.UniqueConstraint(
            "company_id",
            "field_name",
            "observation_id",
            name="uq_company_field_facts_company_field_observation",
        ),
    )
    op.create_index(
        "ix_company_field_facts_company_id", "company_field_facts", ["company_id"]
    )
    op.create_index(
        "ix_company_field_facts_observation_id",
        "company_field_facts",
        ["observation_id"],
    )
    op.create_index(
        "ix_company_field_facts_company_field",
        "company_field_facts",
        ["company_id", "field_name"],
    )

    op.create_table(
        "discovery_runs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("source_name", sa.String(length=64), nullable=False),
        sa.Column("job_type", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("scope", postgresql.JSONB(), nullable=False),
        sa.Column("cursor_state", postgresql.JSONB(), nullable=False),
        sa.Column("licence_snapshot", sa.Text(), nullable=True),
        sa.Column("attribution_snapshot", sa.Text(), nullable=True),
        sa.Column("max_records", sa.Integer(), nullable=False),
        sa.Column("examined", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("eligible", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("staged", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "queued_for_ingest", sa.Integer(), nullable=False, server_default="0"
        ),
        sa.Column("ingested", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("skipped", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("failed", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("result_counts", postgresql.JSONB(), nullable=False),
        sa.Column("pinned_file_path", sa.String(length=1000), nullable=True),
        sa.Column("pinned_file_checksum", sa.String(length=64), nullable=True),
        sa.Column("pinned_file_url", sa.String(length=1000), nullable=True),
        sa.Column("pinned_file_version", sa.String(length=255), nullable=True),
        sa.Column("error_summary", sa.Text(), nullable=True),
        sa.Column("created_by_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"]),
    )
    op.create_index("ix_discovery_runs_source_name", "discovery_runs", ["source_name"])
    op.create_index("ix_discovery_runs_status", "discovery_runs", ["status"])

    op.create_table(
        "discovery_candidates",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("run_id", sa.Uuid(), nullable=True),
        sa.Column("source_name", sa.String(length=64), nullable=False),
        sa.Column("external_id", sa.String(length=255), nullable=False),
        sa.Column("country_code", sa.String(length=2), nullable=True),
        sa.Column("priority", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("skip_reason", sa.String(length=64), nullable=True),
        sa.Column("raw_hint", postgresql.JSONB(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["run_id"], ["discovery_runs.id"]),
        sa.UniqueConstraint(
            "source_name",
            "external_id",
            name="uq_discovery_candidates_source_external_id",
        ),
    )
    op.create_index(
        "ix_discovery_candidates_run_id", "discovery_candidates", ["run_id"]
    )
    op.create_index(
        "ix_discovery_candidates_source_name",
        "discovery_candidates",
        ["source_name"],
    )
    op.create_index(
        "ix_discovery_candidates_status", "discovery_candidates", ["status"]
    )
    op.create_index(
        "ix_discovery_candidates_country_code",
        "discovery_candidates",
        ["country_code"],
    )
    op.create_index(
        "ix_discovery_candidates_status_country_priority",
        "discovery_candidates",
        ["status", "country_code", "priority"],
    )

    op.drop_constraint(
        "uq_company_identifiers_type_value_jurisdiction",
        "company_identifiers",
        type_="unique",
    )
    op.create_index(
        "uq_company_identifiers_type_value_jurisdiction",
        "company_identifiers",
        [
            "identifier_type",
            "identifier_value",
            sa.text("COALESCE(issuing_jurisdiction, '')"),
        ],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index(
        "uq_company_identifiers_type_value_jurisdiction",
        table_name="company_identifiers",
    )
    op.create_unique_constraint(
        "uq_company_identifiers_type_value_jurisdiction",
        "company_identifiers",
        ["identifier_type", "identifier_value", "issuing_jurisdiction"],
    )
    op.drop_index(
        "ix_discovery_candidates_status_country_priority",
        table_name="discovery_candidates",
    )
    op.drop_index("ix_discovery_candidates_country_code", table_name="discovery_candidates")
    op.drop_index("ix_discovery_candidates_status", table_name="discovery_candidates")
    op.drop_index("ix_discovery_candidates_source_name", table_name="discovery_candidates")
    op.drop_index("ix_discovery_candidates_run_id", table_name="discovery_candidates")
    op.drop_table("discovery_candidates")
    op.drop_index("ix_discovery_runs_status", table_name="discovery_runs")
    op.drop_index("ix_discovery_runs_source_name", table_name="discovery_runs")
    op.drop_table("discovery_runs")
    op.drop_index("ix_company_field_facts_company_field", table_name="company_field_facts")
    op.drop_index("ix_company_field_facts_observation_id", table_name="company_field_facts")
    op.drop_index("ix_company_field_facts_company_id", table_name="company_field_facts")
    op.drop_table("company_field_facts")
    op.drop_constraint(
        "fk_source_records_latest_observation",
        "company_source_records",
        type_="foreignkey",
    )
    op.drop_column("company_source_records", "latest_observation_id")
    op.drop_index(
        "ix_company_source_observations_ingestion_job_id",
        table_name="company_source_observations",
    )
    op.drop_index(
        "ix_company_source_observations_payload_hash",
        table_name="company_source_observations",
    )
    op.drop_index(
        "ix_company_source_observations_source_record_id",
        table_name="company_source_observations",
    )
    op.drop_table("company_source_observations")
    op.drop_constraint("ck_companies_entity_type", "companies", type_="check")
    op.drop_index("ix_companies_entity_type_country", table_name="companies")
    op.drop_index("ix_companies_entity_type", table_name="companies")
    op.drop_column("companies", "entity_type")
