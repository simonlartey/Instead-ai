"""let people ask for a business

Revision ID: b36d0f8a52c7
Revises: 91d4e6a7c25b
Create Date: 2026-12-26 04:40:00

"""
from alembic import op
import sqlalchemy as sa

revision = 'b36d0f8a52c7'
down_revision = '91d4e6a7c25b'
branch_labels = None
depends_on = None

OPEN = "state IN ('waiting', 'checking', 'confirmed')"


# The role of the business pages gets no right to this table at all. So
# not even a query with a mistake can show who asked for a business.
def upgrade():
    op.create_table(
        'business_requests',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('is_synthetic', sa.Boolean(), nullable=False),
        sa.Column('community_id', sa.Integer(), nullable=False),
        sa.Column('is_new', sa.Boolean(), nullable=False),
        sa.Column('business_id', sa.Integer(), nullable=True),
        sa.Column('name', sa.String(length=120), nullable=False),
        sa.Column('address', sa.String(length=200), nullable=True),
        sa.Column('message', sa.String(length=500), nullable=True),
        sa.Column('request_id', sa.Uuid(), nullable=False),
        sa.Column('state', sa.String(length=20), nullable=False),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.Column('method', sa.String(length=20), nullable=True),
        sa.Column('code_hash', sa.LargeBinary(), nullable=True),
        sa.Column('code_expires_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('tries_left', sa.SmallInteger(), nullable=False),
        sa.Column('confirmed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('reviewer_id', sa.Integer(), nullable=True),
        sa.Column('reason', sa.String(length=300), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('closed_at', sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("state IN ('waiting', 'checking', 'confirmed', 'approved', 'rejected', 'withdrawn')", name='ck_business_requests_state'),
        sa.CheckConstraint("method IN ('phone', 'visit', 'letter')", name='ck_business_requests_method'),
        sa.CheckConstraint('CASE WHEN is_new THEN address IS NOT NULL ELSE business_id IS NOT NULL END', name='ck_business_requests_kind'),
        sa.CheckConstraint("(state = 'checking') = (code_hash IS NOT NULL) AND (code_hash IS NULL) = (code_expires_at IS NULL)", name='ck_business_requests_code'),
        sa.CheckConstraint("state NOT IN ('confirmed', 'approved') OR confirmed_at IS NOT NULL", name='ck_business_requests_confirmed'),
        sa.CheckConstraint("state <> 'approved' OR business_id IS NOT NULL", name='ck_business_requests_approved'),
        sa.CheckConstraint('reviewer_id <> user_id', name='ck_business_requests_reviewer'),
        sa.CheckConstraint("(state IN ('approved', 'rejected', 'withdrawn')) = (closed_at IS NOT NULL)", name='ck_business_requests_closed'),
        sa.ForeignKeyConstraint(['user_id', 'is_synthetic'], ['users.id', 'users.is_synthetic'], name='fk_business_requests_user', ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['community_id', 'is_synthetic'], ['communities.id', 'communities.is_synthetic'], name='fk_business_requests_community'),
        sa.ForeignKeyConstraint(['business_id', 'is_synthetic'], ['businesses.id', 'businesses.is_synthetic'], name='fk_business_requests_business', ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['reviewer_id'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('user_id', 'request_id', name='uq_business_requests_request'),
    )
    op.create_index('uq_business_requests_open', 'business_requests', ['user_id', 'business_id'], unique=True, postgresql_where=sa.text(OPEN))
    op.create_index('ix_business_requests_state', 'business_requests', ['state', 'id'], unique=False)
    op.create_index('ix_business_requests_business', 'business_requests', ['business_id'], unique=False)


def downgrade():
    op.drop_table('business_requests')
