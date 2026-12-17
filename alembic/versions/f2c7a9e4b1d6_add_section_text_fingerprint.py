"""Add `section_versions.text_fingerprint`, the `usc-text-v1` fingerprint.

The 32-byte SHA-256 digest of each version's canonical text under the
`usc-text-v1` profile of `verify-law-doc` (ADR-0127), and an index for the
lookup by fingerprint. Nullable: new loads write it, and
`python -m ingest fingerprints` fills the rows that predate this migration.

Revision ID: f2c7a9e4b1d6
Revises: b5e1d8f3c2a9
Create Date: 2026-12-17
"""

import sqlalchemy as sa

from alembic import op

revision = "f2c7a9e4b1d6"
down_revision = "b5e1d8f3c2a9"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "section_versions", sa.Column("text_fingerprint", sa.LargeBinary(), nullable=True)
    )
    op.create_index(
        "ix_section_versions_text_fingerprint", "section_versions", ["text_fingerprint"]
    )


def downgrade() -> None:
    op.drop_index("ix_section_versions_text_fingerprint", table_name="section_versions")
    op.drop_column("section_versions", "text_fingerprint")
