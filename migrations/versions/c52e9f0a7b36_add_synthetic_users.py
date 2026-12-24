"""add synthetic users

Revision ID: c52e9f0a7b36
Revises: 8b41c7d92e05
Create Date: 2026-12-24 00:24:31.502913

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'c52e9f0a7b36'
down_revision = '8b41c7d92e05'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        'users',
        sa.Column('is_synthetic', sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.create_check_constraint(
        'ck_users_synthetic_without_sign_in',
        'users',
        'NOT is_synthetic OR (google_sub IS NULL AND password_hash IS NULL)',
    )


def downgrade():
    op.drop_constraint('ck_users_synthetic_without_sign_in', 'users', type_='check')
    op.drop_column('users', 'is_synthetic')
