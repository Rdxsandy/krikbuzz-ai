"""Create the match center tables."""
from alembic import op
import sqlalchemy as sa

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("users",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("email", sa.String(255), nullable=False, unique=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("role", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("role IN ('fan', 'admin')"))
    op.create_table("matches",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("team_a", sa.String(80), nullable=False),
        sa.Column("team_b", sa.String(80), nullable=False),
        sa.Column("format_overs", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("current_innings", sa.Integer(), nullable=False),
        sa.Column("current_over", sa.Integer(), nullable=False),
        sa.Column("last_seq", sa.Integer(), nullable=False),
        sa.Column("cycle", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False))
    op.create_table("balls",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("match_id", sa.String(64), sa.ForeignKey("matches.id", ondelete="CASCADE"), nullable=False),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("cycle", sa.Integer(), nullable=False),
        sa.Column("innings", sa.Integer(), nullable=False),
        sa.Column("over_num", sa.Integer(), nullable=False),
        sa.Column("ball_in_over", sa.Integer(), nullable=False),
        sa.Column("batter", sa.String(100), nullable=False),
        sa.Column("non_striker", sa.String(100), nullable=False),
        sa.Column("bowler", sa.String(100), nullable=False),
        sa.Column("runs_batter", sa.Integer(), nullable=False),
        sa.Column("runs_extras", sa.Integer(), nullable=False),
        sa.Column("extra_type", sa.String(20)),
        sa.Column("is_legal", sa.Boolean(), nullable=False),
        sa.Column("is_wicket", sa.Boolean(), nullable=False),
        sa.Column("wicket_type", sa.String(30)),
        sa.Column("player_out", sa.String(100)),
        sa.Column("commentary", sa.Text()),
        sa.Column("scorecard", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("match_id", "seq", name="uq_balls_match_seq"))
    op.create_index("ix_balls_over", "balls", ["match_id", "cycle", "innings", "over_num"])
    op.create_table("predictions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("match_id", sa.String(64), sa.ForeignKey("matches.id", ondelete="CASCADE"), nullable=False),
        sa.Column("cycle", sa.Integer(), nullable=False),
        sa.Column("innings", sa.Integer(), nullable=False),
        sa.Column("over_num", sa.Integer(), nullable=False),
        sa.Column("bucket", sa.String(10), nullable=False),
        sa.Column("points_awarded", sa.Integer()),
        sa.UniqueConstraint("user_id", "match_id", "cycle", "innings", "over_num", name="uq_predictions_one_per_over"))
    op.create_table("chat_messages",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("match_id", sa.String(64), sa.ForeignKey("matches.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_name", sa.String(120), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_chat_match_created", "chat_messages", ["match_id", "created_at"])
    op.create_table("innings_summaries",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("match_id", sa.String(64), sa.ForeignKey("matches.id", ondelete="CASCADE"), nullable=False),
        sa.Column("cycle", sa.Integer(), nullable=False),
        sa.Column("innings", sa.Integer(), nullable=False),
        sa.Column("highlights", sa.JSON(), nullable=False),
        sa.UniqueConstraint("match_id", "cycle", "innings"))


def downgrade():
    for table in ("innings_summaries", "chat_messages", "predictions", "balls", "matches", "users"):
        op.drop_table(table)
