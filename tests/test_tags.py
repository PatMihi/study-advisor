"""The scoring of topics, without calling any model."""

import json

import pytest

from study_advisor import config
from study_advisor.enrich import tags, topics


def subject(name="Etika", outcomes="Vie rozlíšiť dobro a zlo."):
    return {"code": "X1", "name": name, "goal": "", "outcomes": outcomes} | {
        "outline": "",
        "syllabus": "",
    }


def test_agreement_ignores_topics_that_both_find_unimportant():
    person = {"X1": dict.fromkeys(topics.TOPICS, 0.0) | {"matematika": 3, "cudzie jazyky": 2}}
    model = {
        "X1": dict.fromkeys(topics.TOPICS, 0.0) | {"matematika": 2.6, "financie a poistenie": 2}
    }
    result = tags.agreement(person, model)
    assert result["f1"] == pytest.approx(0.5)  # one found, one missed, one too many
    assert result["far"] == 2


def test_changed_text_needs_new_scores():
    saved = {"X1": {"text": topics.text_id(topics.subject_text(subject()))}}
    assert not tags.outdated(subject(), saved)
    assert tags.outdated(subject(outcomes="Vie niečo iné."), saved)


@pytest.mark.parametrize("name", ["Odborná prax II", "Seminár k bakalárskej práci I"])
def test_placements_and_thesis_seminars_are_not_scored(name):
    assert not tags.outdated(subject(name), {})


def test_saved_scores_are_complete():
    saved = json.loads(config.TOPIC_SCORES.read_text(encoding="utf-8"))
    assert all(set(entry["scores"]) == set(topics.TOPICS) for entry in saved.values())
    assert all(0 <= s <= 3 for entry in saved.values() for s in entry["scores"].values())
    assert set(tags._person()) <= set(saved)
