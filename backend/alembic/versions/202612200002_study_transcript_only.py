"""store only the original study transcript, drop generated summaries

Revision ID: 202612200002
Revises: 202612200001
Create Date: 2026-12-20
"""

from alembic import op
import sqlalchemy as sa


revision = "202612200002"
down_revision = "202612200001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("study_note", sa.Column("transcript_html", sa.Text(), nullable=True))
    op.add_column("study_note", sa.Column("transcript_text", sa.Text(), nullable=True))
    op.drop_column("study_note", "summary_html")
    op.drop_column("study_note", "summary_text")
    op.drop_column("study_note", "content_html")
    op.drop_column("study_note", "content_text")


def downgrade() -> None:
    op.add_column("study_note", sa.Column("content_text", sa.Text(), nullable=True))
    op.add_column("study_note", sa.Column("content_html", sa.Text(), nullable=True))
    op.add_column("study_note", sa.Column("summary_text", sa.Text(), nullable=True))
    op.add_column("study_note", sa.Column("summary_html", sa.Text(), nullable=True))
    op.drop_column("study_note", "transcript_text")
    op.drop_column("study_note", "transcript_html")
