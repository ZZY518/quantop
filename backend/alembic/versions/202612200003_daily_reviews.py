"""daily trading review pages and screenshots

Revision ID: 202612200003
Revises: 202612200002
Create Date: 2026-12-20
"""

from alembic import op
import sqlalchemy as sa


revision = "202612200003"
down_revision = "202612200002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "daily_review_day",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("review_date", sa.Date(), nullable=False),
        sa.Column("weekday", sa.String(length=8), nullable=False),
        sa.Column("image_count", sa.Integer(), nullable=False),
        sa.Column("logic_count", sa.Integer(), nullable=False),
        sa.Column("image_only_count", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_daily_review_day_review_date", "daily_review_day", ["review_date"], unique=True)

    op.create_table(
        "daily_review_item",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("day_id", sa.Integer(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("order_no", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("title", sa.String(length=512), nullable=True),
        sa.Column("published_time", sa.String(length=16), nullable=True),
        sa.Column("category", sa.String(length=128), nullable=True),
        sa.Column("paragraphs_json", sa.Text(), nullable=False),
        sa.Column("notes_json", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["day_id"], ["daily_review_day.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("day_id", "position", name="uq_daily_review_item_pos"),
    )
    op.create_index("ix_daily_review_item_day_id", "daily_review_item", ["day_id"])

    op.create_table(
        "daily_review_image",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("day_id", sa.Integer(), nullable=False),
        sa.Column("item_id", sa.Integer(), nullable=False),
        sa.Column("order_no", sa.Integer(), nullable=False),
        sa.Column("filename", sa.String(length=256), nullable=False),
        sa.Column("original_name", sa.String(length=128), nullable=False),
        sa.Column("caption", sa.String(length=128), nullable=True),
        sa.Column("times_json", sa.Text(), nullable=False),
        sa.Column("source_mtime", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["day_id"], ["daily_review_day.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["item_id"], ["daily_review_item.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("day_id", "order_no", name="uq_daily_review_image_order"),
    )
    op.create_index("ix_daily_review_image_day_id", "daily_review_image", ["day_id"])
    op.create_index("ix_daily_review_image_item_id", "daily_review_image", ["item_id"])


def downgrade() -> None:
    op.drop_index("ix_daily_review_image_item_id", table_name="daily_review_image")
    op.drop_index("ix_daily_review_image_day_id", table_name="daily_review_image")
    op.drop_table("daily_review_image")
    op.drop_index("ix_daily_review_item_day_id", table_name="daily_review_item")
    op.drop_table("daily_review_item")
    op.drop_index("ix_daily_review_day_review_date", table_name="daily_review_day")
    op.drop_table("daily_review_day")
