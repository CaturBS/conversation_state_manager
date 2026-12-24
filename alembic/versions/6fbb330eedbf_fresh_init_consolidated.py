"""fresh init (consolidated, rebuilt 2026-12-23: title, reply message_id, api_service_name)

Revision ID: 6fbb330eedbf
Revises:
Create Date: 2026-12-09 16:37:00.000000

This is a fresh start, not a migration of live data: the development
database was empty, so the old chain was replaced by this single
revision. It is the consolidated result of the old chain, as
``alembic revision --autogenerate`` would produce it against an empty
Postgres database:

- old 62fadc335b56 fresh init (all base tables)
- old de69c970b220 (``conversation_states.last_message_received_at``)
- old a5ff4b10c939 (``messages.seq`` IDENTITY, ``received_at`` removed)
- old 580a81dc920e (``coordinator_workers`` runtime table)

Dropped on purpose, with no data to preserve:

- ``messages.received_at`` -- replaced by ``seq`` as the arrival
  order; ``created_at`` already records when the row was created.
- ``application_states`` -- the model existed but was never in
  ``Base.metadata`` and never had a migration; its job is now done by
  ``coordinator_workers``. The model and its repository were removed
  with this re-init.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = '6fbb330eedbf'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('conversation_states',
    sa.Column('conversation_id', postgresql.UUID(as_uuid=True), nullable=False),
    sa.Column('title', sa.Text(), nullable=True),
    sa.Column('current_state_id', sa.String(length=100), nullable=True),
    sa.Column('status', sa.Enum('RUNNING', 'WAITING', 'COMPLETED', 'FAILED', name='conversation_status', native_enum=False, length=20), server_default='RUNNING', nullable=False),
    sa.Column('context', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('version', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('last_message_received_at', sa.DateTime(timezone=True), nullable=True),
    sa.PrimaryKeyConstraint('conversation_id')
    )
    op.create_table('messages',
    sa.Column('message_id', postgresql.UUID(as_uuid=True), nullable=False),
    sa.Column('conversation_id', postgresql.UUID(as_uuid=True), nullable=False),
    sa.Column('chat_id', sa.BigInteger(), nullable=False),
    sa.Column('seq', sa.BigInteger(), sa.Identity(start=1, increment=1, always=True), nullable=False),
    sa.Column('content', sa.Text(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('message_id'),
    sa.UniqueConstraint('conversation_id', 'chat_id', name='uq_messages_conversation_chat'),
    sa.UniqueConstraint('seq', name='uq_messages_seq')
    )
    op.create_table('conversation_history',
    sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
    sa.Column('conversation_id', postgresql.UUID(as_uuid=True), nullable=False),
    sa.Column('sequence_no', sa.Integer(), nullable=False),
    sa.Column('event_type', sa.String(length=30), nullable=False),
    sa.Column('origin', sa.String(length=20), nullable=False),
    sa.Column('status', sa.String(length=20), nullable=True),
    sa.Column('state_id', sa.String(length=100), nullable=True),
    sa.Column('source_history_id', postgresql.UUID(as_uuid=True), nullable=True),
    sa.Column('context_before', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('context_after', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('result', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('next_state_id', sa.String(length=100), nullable=True),
    sa.Column('api_service_name', sa.String(length=100), nullable=True),
    sa.Column('event_data', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('started_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("event_type IN ('STATE_EXECUTION', 'CONTEXT_INTERVENTION')", name='ck_history_event_type'),
    sa.CheckConstraint("origin IN ('EXECUTED', 'COPIED', 'MANUAL')", name='ck_history_origin'),
    sa.CheckConstraint("status IS NULL OR status IN ('SUCCESS', 'SUSPEND', 'FAILED')", name='ck_history_status'),
    sa.ForeignKeyConstraint(['conversation_id'], ['conversation_states.conversation_id'], ),
    sa.ForeignKeyConstraint(['source_history_id'], ['conversation_history.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('conversation_id', 'sequence_no', name='uq_conversation_history_sequence')
    )
    op.create_index(op.f('ix_conversation_history_source_history_id'), 'conversation_history', ['source_history_id'], unique=False)
    op.create_index(op.f('ix_conversation_history_api_service_name'), 'conversation_history', ['api_service_name'], unique=False)
    op.create_table('conversation_waiting_states',
    sa.Column('conversation_id', postgresql.UUID(as_uuid=True), nullable=False),
    sa.Column('last_processed_message_id', postgresql.UUID(as_uuid=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['conversation_id'], ['conversation_states.conversation_id'], ),
    sa.ForeignKeyConstraint(['last_processed_message_id'], ['messages.message_id'], ),
    sa.PrimaryKeyConstraint('conversation_id')
    )
    op.create_table('reply_streams',
    sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
    sa.Column('request_id', postgresql.UUID(as_uuid=True), nullable=False),
    sa.Column('message_id', postgresql.UUID(as_uuid=True), nullable=False),
    sa.Column('conversation_id', postgresql.UUID(as_uuid=True), nullable=False),
    sa.Column('chat_id', sa.BigInteger(), nullable=False),
    sa.Column('reply_token', sa.String(length=128), nullable=False),
    sa.Column('status', sa.String(length=20), server_default='OPEN', nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint("status IN ('OPEN', 'COMPLETED')", name='ck_reply_streams_status'),
    sa.ForeignKeyConstraint(['conversation_id', 'chat_id'], ['messages.conversation_id', 'messages.chat_id'], name='fk_reply_streams_message'),
    sa.ForeignKeyConstraint(['message_id'], ['messages.message_id'], ),
    sa.UniqueConstraint('message_id', name='uq_reply_streams_message_id'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('conversation_id', 'chat_id', name='uq_reply_streams_conversation_chat'),
    sa.UniqueConstraint('reply_token', name='uq_reply_streams_reply_token'),
    sa.UniqueConstraint('request_id', name='uq_reply_streams_request_id')
    )
    op.create_index(op.f('ix_reply_streams_conversation_id'), 'reply_streams', ['conversation_id'], unique=False)
    op.create_index(op.f('ix_reply_streams_message_id'), 'reply_streams', ['message_id'], unique=False)
    op.create_table('reply_messages',
    sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
    sa.Column('stream_id', postgresql.UUID(as_uuid=True), nullable=False),
    sa.Column('sequence_no', sa.Integer(), nullable=False),
    sa.Column('type', sa.String(length=30), server_default='TEXT', nullable=False),
    sa.Column('text', sa.Text(), nullable=True),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('metadata', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['stream_id'], ['reply_streams.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('stream_id', 'sequence_no', name='uq_reply_messages_stream_sequence')
    )
    op.create_index(op.f('ix_reply_messages_stream_id'), 'reply_messages', ['stream_id'], unique=False)
    # One row per live coordinator worker. worker_id is generated fresh
    # on every process start, so rows from a previous restart are stale
    # by definition; the coordinator purges rows not updated within
    # its stale window and scans from the smallest last_seen_seq
    # across the remaining (live) workers.
    op.create_table('coordinator_workers',
    sa.Column('worker_id', postgresql.UUID(as_uuid=True), nullable=False),
    sa.Column('last_seen_seq', sa.BigInteger(), nullable=True),
    sa.Column('started_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('worker_id')
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table('coordinator_workers')
    op.drop_index(op.f('ix_reply_messages_stream_id'), table_name='reply_messages')
    op.drop_table('reply_messages')
    op.drop_index(op.f('ix_reply_streams_message_id'), table_name='reply_streams')
    op.drop_index(op.f('ix_reply_streams_conversation_id'), table_name='reply_streams')
    op.drop_table('reply_streams')
    op.drop_table('conversation_waiting_states')
    op.drop_index(op.f('ix_conversation_history_api_service_name'), table_name='conversation_history')
    op.drop_index(op.f('ix_conversation_history_source_history_id'), table_name='conversation_history')
    op.drop_table('conversation_history')
    op.drop_table('messages')
    op.drop_table('conversation_states')
