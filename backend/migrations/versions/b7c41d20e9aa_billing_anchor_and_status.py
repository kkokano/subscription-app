"""請求日の基準日化と、解約の記録・メモの追加

Revision ID: b7c41d20e9aa
Revises: a353497d498a
Create Date: 2026-12-16 16:40:00

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'b7c41d20e9aa'
down_revision = 'a353497d498a'
branch_labels = None
depends_on = None


def upgrade():
    # 登録済みの日付は、そのまま基準日として引き継ぐ
    op.alter_column(
        'subscriptions', 'next_billing_date', new_column_name='billing_anchor_date'
    )
    op.add_column(
        'subscriptions',
        sa.Column('status', sa.String(length=10), server_default='active', nullable=False),
    )
    op.add_column('subscriptions', sa.Column('canceled_on', sa.Date(), nullable=True))
    op.add_column('subscriptions', sa.Column('cancel_url', sa.String(length=500), nullable=True))
    op.add_column('subscriptions', sa.Column('memo', sa.String(length=500), nullable=True))


def downgrade():
    op.drop_column('subscriptions', 'memo')
    op.drop_column('subscriptions', 'cancel_url')
    op.drop_column('subscriptions', 'canceled_on')
    op.drop_column('subscriptions', 'status')
    op.alter_column(
        'subscriptions', 'billing_anchor_date', new_column_name='next_billing_date'
    )
