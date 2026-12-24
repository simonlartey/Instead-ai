import json
import socket

import pytest

from evaluation import __main__ as command
from evaluation.metrics import firm_needs_met, ndcg_at_k
from evaluation.runner import score_question, summarize
from evaluation.town import load_places, load_questions


def test_ndcg_matches_a_hand_worked_example():
    # Results: 1/1 + 0 + 3/2 = 2.5
    # Best:    3/1 + 1/1.58496 + 1/2 = 4.13093
    assert ndcg_at_k([1, 0, 2], [2, 1, 1]) == pytest.approx(
        2.5 / 4.13093,
        abs=1e-5,
    )


@pytest.mark.parametrize(
    ("ranked", "expected"),
    (
        ([2, 1, 0], 1),
        ([0, 0, 0, 0, 0, 2, 1], 0),
        ([], 0),
    ),
)
def test_ndcg_best_and_worst_cases(ranked, expected):
    assert ndcg_at_k(ranked, [1, 2]) == expected


def test_ndcg_counts_only_the_first_five_as_possible():
    assert ndcg_at_k([1] * 5, [1] * 8) == 1


def test_ndcg_needs_a_relevant_place():
    with pytest.raises(ValueError):
        ndcg_at_k([0], [0])


def test_firm_needs_match_a_hand_worked_example():
    # 2 + 1 + 0 of 6 needs. The fourth result does not count.
    results = [[True, True], [True, False], [False] * 2, [True] * 2]

    assert firm_needs_met(results) == 0.5


def test_missing_results_meet_no_firm_needs():
    assert firm_needs_met([[True, True]]) == pytest.approx(1 / 3)
    assert firm_needs_met([]) == 0


def test_scores_are_repeatable_without_network(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("The network must not be used.")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    places = load_places()
    questions = load_questions()[:3]

    first, second = (
        summarize([score_question(q, places) for q in questions])
        for _ in range(2)
    )

    assert first == second


def test_held_out_questions_need_their_own_flag(capsys):
    held_out = {q.id for q in load_questions() if q.held_out}

    def printed_ids(*arguments):
        assert command.main(list(arguments)) == 0

        return {
            line.split()[0]
            for line in capsys.readouterr().out.splitlines()
            if line.startswith("q") and line[1:3].isdigit()
        }

    assert not printed_ids() & held_out
    assert printed_ids("--held-out") == held_out


@pytest.mark.parametrize(
    ("change", "result"),
    ((-0.01, 0), (0, 0), (0.01, 1)),
)
def test_check_fails_only_when_a_score_drops(
    monkeypatch,
    tmp_path,
    change,
    result,
):
    baseline = tmp_path / "baseline.json"
    monkeypatch.setattr(command, "BASELINE", baseline)
    command.main(["--save-baseline"])

    saved = json.loads(baseline.read_text())
    saved["ndcg_at_5"] += change
    baseline.write_text(json.dumps(saved))

    assert command.main(["--check"]) == result


def test_check_fails_when_the_questions_change(
    monkeypatch,
    tmp_path,
):
    baseline = tmp_path / "baseline.json"
    monkeypatch.setattr(command, "BASELINE", baseline)
    command.main(["--save-baseline"])

    saved = json.loads(baseline.read_text())
    del saved["questions"]["q01"]
    baseline.write_text(json.dumps(saved))

    assert command.main(["--check"]) == 1
