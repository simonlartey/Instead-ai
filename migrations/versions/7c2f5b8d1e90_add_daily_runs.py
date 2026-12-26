"""remember when the daily work was done

Revision ID: 7c2f5b8d1e90
Revises: 5e9d3c71ab84
Create Date: 2026-12-25 21:00:00

"""
from alembic import op
import sqlalchemy as sa

revision = '7c2f5b8d1e90'
down_revision = '5e9d3c71ab84'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'daily_runs',
        sa.Column('part', sa.String(length=20), nullable=False),
        sa.Column('day', sa.Date(), nullable=False),
        sa.Column('finished_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('part'),
    )


def downgrade():
    op.drop_table('daily_runs')
