import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean

from evaluation.runner import Score, score_question, summarize
from evaluation.town import (
    load_places,
    load_questions,
    load_sealed,
    note_opening,
)


BASELINE = Path(__file__).parent / "baseline.json"
METRICS = ("ndcg_at_5", "firm_needs_top_3")


def print_scores(scores: list[Score]) -> None:
    print("question  NDCG@5  firm needs  time     text")

    for score in scores:
        print(
            f"{score.question.id:<8}  {score.ndcg:6.3f}  "
            f"{score.firm_needs:10.0%}  "
            f"{score.milliseconds:4.1f} ms  {score.question.text}"
        )

    print(
        f"{'overall':<8}  {mean(s.ndcg for s in scores):6.3f}  "
        f"{mean(s.firm_needs for s in scores):10.0%}  "
        f"{mean(s.milliseconds for s in scores):4.1f} ms"
    )
    print(
        f"{'best':<8}  {1:6.3f}  "
        f"{mean(s.best_firm_needs for s in scores):10.0%}"
    )


def find_drops(summary: dict, baseline: dict) -> list[str]:
    """Describe each overall score that is below the baseline."""

    if summary["questions"].keys() != baseline["questions"].keys():
        return ["The questions changed. Save a new baseline."]

    return [
        f"{metric} dropped from {baseline[metric]} "
        f"to {summary[metric]}"
        for metric in METRICS
        if summary[metric] < baseline[metric]
    ]


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m evaluation",
        description="Score search on an invented town, offline.",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--check",
        action="store_true",
        help="fail if a score is below the saved baseline",
    )
    mode.add_argument(
        "--save-baseline",
        action="store_true",
        help="save the current scores as the baseline",
    )
    mode.add_argument(
        "--held-out",
        action="store_true",
        help="score only the held-out questions",
    )
    mode.add_argument(
        "--sealed",
        metavar="REASON",
        help="score only the sealed questions, and write down why",
    )
    options = parser.parse_args(arguments)

    places = load_places()

    if options.sealed is not None:
        if not options.sealed.strip():
            parser.error("Say which finished change you want to confirm.")

        today = datetime.now(timezone.utc).date()
        times = note_opening(options.sealed, today.isoformat())
        print_scores(
            [score_question(question, places) for question in load_sealed()]
        )
        print(f"\nThe sealed questions were used {times} times so far.")

        return 0

    scores = [
        score_question(question, places)
        for question in load_questions()
        if question.held_out is options.held_out
    ]
    print_scores(scores)

    if options.held_out:
        return 0

    print(
        "\nThe 10 held-out questions, which were used before, and the "
        "sealed ones were not scored. Use --sealed only to confirm a "
        "finished change."
    )
    summary = summarize(scores)

    if options.save_baseline:
        BASELINE.write_text(json.dumps(summary, indent=2) + "\n")
        print("The baseline was saved.")

    if options.check:
        drops = find_drops(
            summary,
            json.loads(BASELINE.read_text("utf-8")),
        )
        print("\n".join(drops) or "No score is below the baseline.")

        return 1 if drops else 0

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
