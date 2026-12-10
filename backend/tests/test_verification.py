"""Unit tests for the Ownership Verification Agent."""

from types import SimpleNamespace
import pytest

from app.services.verification import evaluate_answers, generate_verification_questions


def _sample_found_item():
    return SimpleNamespace(
        id="found_1",
        category="wallet",
        location_text="Main Library 2nd Floor",
        distinguishing_marks="Small scratch on corner",
        attributes_json={
            "category": "wallet",
            "brand": "Bellroy",
            "color": "brown",
            "material": "leather",
            "unique_marks": ["small scratch on corner"],
        },
        hidden_details={
            "contents": "Chase Visa card and Campus Gym membership card",
            "serial_or_id": "BLR-8821",
            "finder_notes": "Blue sticky note tucked behind ID window",
        },
    )


def test_generate_questions_never_leaks_hidden_details_in_question_text():
    item = _sample_found_item()
    questions = generate_verification_questions(item)
    assert 3 <= len(questions) <= 5
    for q in questions:
        q_text = q["question"].lower()
        assert "chase visa" not in q_text
        assert "8821" not in q_text
        assert "blue sticky note" not in q_text


@pytest.mark.asyncio
async def test_evaluate_answers_passes_true_owner():
    item = _sample_found_item()
    questions = generate_verification_questions(item)
    answers = []
    for q in questions:
        exp = q["expected"]
        answers.append({"question_id": q["id"], "answer": exp})

    res = await evaluate_answers(questions, answers, item)
    assert res["passed"] is True
    assert res["status"] == "passed"
    assert res["confidence"] >= 65.0


@pytest.mark.asyncio
async def test_evaluate_answers_flags_vague_and_repeated_failures():
    item = _sample_found_item()
    questions = generate_verification_questions(item)
    vague_answers = [{"question_id": q["id"], "answer": "idk"} for q in questions]

    res = await evaluate_answers(
        questions,
        vague_answers,
        item,
        prior_attempts=2,
        other_claimants_count=1,
    )
    assert res["passed"] is False
    assert res["status"] == "flagged"
    assert "vague_or_evasive_answers" in res["fraud_flags"]
    assert "repeated_failed_attempts" in res["fraud_flags"]
    assert "multiple_claimants_on_item" in res["fraud_flags"]
