"""company schema and ingestion jobs

Revision ID: 0003_company_schema
Revises: 0002_users_and_refresh_tokens
Create Date: 2026-12-23

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003_company_schema"
down_revision: Union[str, None] = "0002_users_and_refresh_tokens"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "data_sources",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("source_type", sa.String(length=32), nullable=False),
        sa.Column("base_url", sa.String(length=500), nullable=True),
        sa.Column("jurisdiction", sa.String(length=16), nullable=True),
        sa.Column("terms_url", sa.String(length=500), nullable=True),
        sa.Column("licence_reference", sa.String(length=255), nullable=True),
        sa.Column("attribution_requirements", sa.Text(), nullable=True),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index("ix_data_sources_name", "data_sources", ["name"], unique=True)

    op.create_table(
        "companies",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("canonical_name", sa.String(length=500), nullable=False),
        sa.Column("normalized_name", sa.String(length=500), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("website_url", sa.String(length=500), nullable=True),
        sa.Column("primary_domain", sa.String(length=255), nullable=True),
        sa.Column("country_code", sa.String(length=2), nullable=True),
        sa.Column("headquarters_location", sa.String(length=255), nullable=True),
        sa.Column("founded_year", sa.Integer(), nullable=True),
        sa.Column("company_status", sa.String(length=64), nullable=True),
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
    )
    op.create_index("ix_companies_normalized_name", "companies", ["normalized_name"])
    op.create_index("ix_companies_primary_domain", "companies", ["primary_domain"])
    op.create_index("ix_companies_country_code", "companies", ["country_code"])
    op.create_index("ix_companies_company_status", "companies", ["company_status"])

    op.create_table(
        "ingestion_jobs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("source_id", sa.Uuid(), nullable=False),
        sa.Column("created_by_id", sa.Uuid(), nullable=True),
        sa.Column("job_type", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("records_processed", sa.Integer(), nullable=False),
        sa.Column("records_failed", sa.Integer(), nullable=False),
        sa.Column("retry_count", sa.Integer(), nullable=False),
        sa.Column("error_summary", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["source_id"], ["data_sources.id"]),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"]),
    )
    op.create_index("ix_ingestion_jobs_source_id", "ingestion_jobs", ["source_id"])
    op.create_index("ix_ingestion_jobs_status", "ingestion_jobs", ["status"])

    op.create_table(
        "company_source_records",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("company_id", sa.Uuid(), nullable=True),
        sa.Column("data_source_id", sa.Uuid(), nullable=False),
        sa.Column("external_id", sa.String(length=255), nullable=False),
        sa.Column("raw_payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "normalized_payload", postgresql.JSONB(astext_type=sa.Text()), nullable=True
        ),
        sa.Column(
            "collected_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("provider_updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("payload_hash", sa.String(length=64), nullable=False),
        sa.Column("ingestion_job_id", sa.Uuid(), nullable=True),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"]),
        sa.ForeignKeyConstraint(["data_source_id"], ["data_sources.id"]),
        sa.ForeignKeyConstraint(["ingestion_job_id"], ["ingestion_jobs.id"]),
        sa.UniqueConstraint(
            "data_source_id",
            "external_id",
            name="uq_source_records_source_external_id",
        ),
    )
    op.create_index(
        "ix_company_source_records_company_id", "company_source_records", ["company_id"]
    )
    op.create_index(
        "ix_company_source_records_data_source_id",
        "company_source_records",
        ["data_source_id"],
    )
    op.create_index(
        "ix_company_source_records_payload_hash",
        "company_source_records",
        ["payload_hash"],
    )
    op.create_index(
        "ix_company_source_records_ingestion_job_id",
        "company_source_records",
        ["ingestion_job_id"],
    )
    op.create_index(
        "ix_company_source_records_raw_payload",
        "company_source_records",
        ["raw_payload"],
        postgresql_using="gin",
    )

    op.create_table(
        "company_identifiers",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("identifier_type", sa.String(length=64), nullable=False),
        sa.Column("identifier_value", sa.String(length=255), nullable=False),
        sa.Column("issuing_jurisdiction", sa.String(length=16), nullable=True),
        sa.Column("source_record_id", sa.Uuid(), nullable=True),
        sa.Column("verified_status", sa.String(length=32), nullable=False),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"]),
        sa.ForeignKeyConstraint(["source_record_id"], ["company_source_records.id"]),
        sa.UniqueConstraint(
            "identifier_type",
            "identifier_value",
            "issuing_jurisdiction",
            name="uq_company_identifiers_type_value_jurisdiction",
        ),
    )
    op.create_index(
        "ix_company_identifiers_company_id", "company_identifiers", ["company_id"]
    )

    op.create_table(
        "company_domains",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("domain", sa.String(length=255), nullable=False),
        sa.Column("verification_status", sa.String(length=32), nullable=False),
        sa.Column("source_record_id", sa.Uuid(), nullable=True),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"]),
        sa.ForeignKeyConstraint(["source_record_id"], ["company_source_records.id"]),
    )
    op.create_index("ix_company_domains_company_id", "company_domains", ["company_id"])
    op.create_index("ix_company_domains_domain", "company_domains", ["domain"])

    op.create_table(
        "company_industries",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("taxonomy", sa.String(length=64), nullable=False),
        sa.Column("industry_code", sa.String(length=64), nullable=True),
        sa.Column("industry_name", sa.String(length=255), nullable=False),
        sa.Column("assignment_method", sa.String(length=32), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"]),
    )
    op.create_index(
        "ix_company_industries_company_id", "company_industries", ["company_id"]
    )

    op.create_table(
        "ingestion_job_logs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("job_id", sa.Uuid(), nullable=False),
        sa.Column("severity", sa.String(length=16), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("metadata", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["job_id"], ["ingestion_jobs.id"]),
    )
    op.create_index("ix_ingestion_job_logs_job_id", "ingestion_job_logs", ["job_id"])

    op.create_table(
        "background_jobs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("job_type", sa.String(length=64), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column(
            "available_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("locked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index("ix_background_jobs_job_type", "background_jobs", ["job_type"])
    op.create_index("ix_background_jobs_status", "background_jobs", ["status"])
    op.create_index("ix_background_jobs_available_at", "background_jobs", ["available_at"])

    op.execute(
        """
        INSERT INTO data_sources (
            id, name, source_type, base_url, jurisdiction,
            terms_url, licence_reference, attribution_requirements, enabled
        ) VALUES
        (
            gen_random_uuid(), 'wikidata', 'knowledge_base',
            'https://www.wikidata.org', NULL,
            'https://www.wikidata.org/wiki/Wikidata:Licensing',
            'CC0', 'Wikidata data is available under CC0.', true
        ),
        (
            gen_random_uuid(), 'csv', 'file_import',
            NULL, NULL, NULL, 'provided dataset',
            'CSV imports must come from a dataset we are allowed to use.', true
        ),
        (
            gen_random_uuid(), 'github', 'code_host',
            'https://api.github.com', NULL,
            'https://docs.github.com/en/site-policy/github-terms/github-terms-of-service',
            'GitHub API terms',
            'Public organisation metadata from the GitHub API.', false
        ),
        (
            gen_random_uuid(), 'companies_house', 'registry',
            'https://api.company-information.service.gov.uk', 'GB',
            'https://www.gov.uk/government/publications/companies-house-accreditation-to-information-fair-traders-scheme',
            'Open Government Licence',
            'Contains Companies House data.', false
        )
        """
    )


def downgrade() -> None:
    op.drop_table("background_jobs")
    op.drop_index("ix_ingestion_job_logs_job_id", table_name="ingestion_job_logs")
    op.drop_table("ingestion_job_logs")
    op.drop_index("ix_company_industries_company_id", table_name="company_industries")
    op.drop_table("company_industries")
    op.drop_index("ix_company_domains_domain", table_name="company_domains")
    op.drop_index("ix_company_domains_company_id", table_name="company_domains")
    op.drop_table("company_domains")
    op.drop_index("ix_company_identifiers_company_id", table_name="company_identifiers")
    op.drop_table("company_identifiers")
    op.drop_index(
        "ix_company_source_records_raw_payload", table_name="company_source_records"
    )
    op.drop_index(
        "ix_company_source_records_ingestion_job_id",
        table_name="company_source_records",
    )
    op.drop_index(
        "ix_company_source_records_payload_hash", table_name="company_source_records"
    )
    op.drop_index(
        "ix_company_source_records_data_source_id", table_name="company_source_records"
    )
    op.drop_index(
        "ix_company_source_records_company_id", table_name="company_source_records"
    )
    op.drop_table("company_source_records")
    op.drop_index("ix_ingestion_jobs_status", table_name="ingestion_jobs")
    op.drop_index("ix_ingestion_jobs_source_id", table_name="ingestion_jobs")
    op.drop_table("ingestion_jobs")
    op.drop_index("ix_companies_company_status", table_name="companies")
    op.drop_index("ix_companies_country_code", table_name="companies")
    op.drop_index("ix_companies_primary_domain", table_name="companies")
    op.drop_index("ix_companies_normalized_name", table_name="companies")
    op.drop_table("companies")
    op.drop_index("ix_data_sources_name", table_name="data_sources")
    op.drop_table("data_sources")
