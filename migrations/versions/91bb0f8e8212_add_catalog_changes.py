"""add catalog changes

Revision ID: 91bb0f8e8212
Revises: c47e9b05d3f1
Create Date: 2026-12-24 23:21:27

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '91bb0f8e8212'
down_revision = 'c47e9b05d3f1'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'business_changes',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('business_id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=True),
        sa.Column('action', sa.String(length=30), nullable=False),
        sa.Column('subject_id', sa.Integer(), nullable=False),
        sa.Column('request_id', sa.Uuid(), nullable=True),
        sa.Column('before', postgresql.JSONB(none_as_null=True), nullable=True),
        sa.Column('after', postgresql.JSONB(none_as_null=True), nullable=True),
        sa.Column('changed_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint("action IN ('offer_added', 'offer_changed', 'offer_deleted', 'hours_changed')", name='ck_business_changes_action'),
        sa.ForeignKeyConstraint(['business_id'], ['businesses.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_business_changes_business', 'business_changes', ['business_id', 'id'], unique=False)
    op.create_index('uq_business_changes_request', 'business_changes', ['business_id', 'request_id'], unique=True, postgresql_where=sa.text('request_id IS NOT NULL'))
    op.add_column('business_locations', sa.Column('hours_version', sa.Integer(), server_default=sa.text('1'), nullable=False))
    op.add_column('catalog_offerings', sa.Column('version', sa.Integer(), server_default=sa.text('1'), nullable=False))


def downgrade():
    op.drop_column('catalog_offerings', 'version')
    op.drop_column('business_locations', 'hours_version')
    op.drop_table('business_changes')
