"""enable github and companies house sources

Revision ID: 0005_enable_github_ch
Revises: 0004_data_foundation
Create Date: 2026-12-28

"""

from typing import Sequence, Union

from alembic import op

revision: str = "0005_enable_github_ch"
down_revision: Union[str, None] = "0004_data_foundation"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("UPDATE data_sources SET enabled = true WHERE name = 'github'")
    op.execute("UPDATE data_sources SET enabled = true WHERE name = 'companies_house'")


def downgrade() -> None:
    op.execute("UPDATE data_sources SET enabled = false WHERE name = 'github'")
    op.execute("UPDATE data_sources SET enabled = false WHERE name = 'companies_house'")
