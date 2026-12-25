"""The work of one day, in the order in which each step needs the last."""

from datetime import datetime, timezone
from typing import NamedTuple

from app.gaps.decisions import make_decisions
from app.needs.groups import group_sentences
from app.opportunities.finding import make_opportunities


class DailyResult(NamedTuple):
    grouped_sentences: int
    decisions: int
    opportunities: int


def run_daily_steps(now: datetime | None = None) -> DailyResult:
    """
    Group sentences, decide about gaps and score them.

    Each step saves its own result and can run again. If one fails, the
    later ones don't run, and the next run starts from the beginning.
    """

    # One moment for all, or a run at midnight would mix two days.
    now = now or datetime.now(timezone.utc)

    return DailyResult(
        grouped_sentences=group_sentences(),
        decisions=make_decisions(now),
        opportunities=make_opportunities(now),
    )
