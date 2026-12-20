"""study notes and screenshots

Revision ID: 202612200001
Revises: 202612140003
Create Date: 2026-12-20
"""

from alembic import op
import sqlalchemy as sa


revision = "202612200001"
down_revision = "202612140003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "study_note",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("note_date", sa.Date(), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("category", sa.String(length=128), nullable=True),
        sa.Column("source_url", sa.String(length=1024), nullable=False),
        sa.Column("source_site", sa.String(length=128), nullable=True),
        sa.Column("summary_html", sa.Text(), nullable=True),
        sa.Column("summary_text", sa.Text(), nullable=True),
        sa.Column("content_html", sa.Text(), nullable=True),
        sa.Column("content_text", sa.Text(), nullable=True),
        sa.Column("screenshot_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("word_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("content_hash", sa.String(length=64), nullable=True),
        sa.Column("last_synced_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_study_note_note_date", "study_note", ["note_date"])
    op.create_index("ix_study_note_source_url", "study_note", ["source_url"], unique=True)

    op.create_table(
        "study_note_image",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("note_id", sa.Integer(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("remote_url", sa.String(length=1024), nullable=False),
        sa.Column("local_path", sa.String(length=512), nullable=False),
        sa.Column("alt", sa.String(length=300), nullable=True),
        sa.Column("content_hash", sa.String(length=64), nullable=True),
        sa.Column("byte_size", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["note_id"], ["study_note.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("note_id", "position", name="uq_study_note_image_pos"),
    )
    op.create_index("ix_study_note_image_note_id", "study_note_image", ["note_id"])


def downgrade() -> None:
    op.drop_index("ix_study_note_image_note_id", table_name="study_note_image")
    op.drop_table("study_note_image")
    op.drop_index("ix_study_note_source_url", table_name="study_note")
    op.drop_index("ix_study_note_note_date", table_name="study_note")
    op.drop_table("study_note")
