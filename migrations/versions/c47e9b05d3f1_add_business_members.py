"""add business members

Revision ID: c47e9b05d3f1
Revises: a1d6e3f82c47
Create Date: 2026-12-24 21:03:38

"""
from alembic import op
import sqlalchemy as sa

revision = 'c47e9b05d3f1'
down_revision = 'a1d6e3f82c47'
branch_labels = None
depends_on = None


def upgrade():
    op.create_unique_constraint('uq_users_kind', 'users', ['id', 'is_synthetic'])
    op.create_table(
        'business_members',
        sa.Column('business_id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('is_synthetic', sa.Boolean(), nullable=False),
        sa.Column('role', sa.String(length=20), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint("role IN ('owner', 'manager', 'staff')", name='ck_business_members_role'),
        sa.ForeignKeyConstraint(['business_id', 'is_synthetic'], ['businesses.id', 'businesses.is_synthetic'], name='fk_business_members_business', ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id', 'is_synthetic'], ['users.id', 'users.is_synthetic'], name='fk_business_members_user', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('business_id', 'user_id')
    )
    op.create_index('ix_business_members_user', 'business_members', ['user_id'], unique=False)


def downgrade():
    op.drop_table('business_members')
    op.drop_constraint('uq_users_kind', 'users', type_='unique')
