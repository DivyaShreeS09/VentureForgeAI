"""Memory must not change because a later message mentions something else.

A question or a what-if never writes a fact. A plain statement that disagrees with something
the user already said is held for their decision; only an explicit correction, a refinement
or a less important topic is applied at once. Everything stays versioned and can be rolled
back."""

import uuid

import pytest
from app.assistant import intent, memory, policy
from app.models.assistant import FactProposal
from sqlalchemy import select
from test_support import (
    FakeModel,
    conversation,
    fact,
    memory_of,
    say,
    share,
    text,
    venture,
)

IDEA = "I want to open a cafe near a college in Chennai."


def start(client, use_model, *, first=None):
    """A venture whose idea has already been stated once."""
    sid = venture(client)
    cid = conversation(client, sid)
    use_model(
        FakeModel(
            extractions=[
                {
                    "facts": [first or fact("idea", "open a cafe", "open a cafe")],
                    "skipped": [],
                }
            ],
            rounds=[[text("Noted.")]],
        )
    )
    say(client, cid, f"{first['quote']}." if first else IDEA)
    return sid, cid


def next_turn(use_model, extraction, reply="Okay."):
    return use_model(
        FakeModel(
            extractions=[{"facts": extraction, "skipped": []}],
            rounds=[[text(reply)]],
        )
    )


def test_an_amount_after_with_is_a_budget_only_with_a_unit_or_currency(
    client, use_model
):
    sid = venture(client)
    cid = conversation(client, sid)
    quote = "start a tiffin service from home with 1.5 lakh"
    use_model(
        FakeModel(
            extractions=[
                {"facts": [fact("budget_inr", "1.5 lakh", quote)], "skipped": []}
            ],
            rounds=[[text("Okay.")]],
        )
    )
    say(client, cid, f"I want to {quote}.")
    assert memory_of(client, sid)["budget_inr"]["value"] == "150000"

    sid = venture(client)
    cid = conversation(client, sid)
    quote = "sell to cafes with 20 seats"
    use_model(
        FakeModel(
            extractions=[{"facts": [fact("budget_inr", "20", quote)], "skipped": []}],
            rounds=[[text("Okay.")]],
        )
    )
    say(client, cid, f"I plan to {quote}.")
    assert "budget_inr" not in memory_of(client, sid)


def test_a_question_about_selling_cups_does_not_change_the_idea(client, use_model):
    sid, cid = start(client, use_model)
    next_turn(
        use_model,
        [fact("idea", "sell cups", "how many cups must I sell")],
        "About 800.",
    )
    events = say(
        client, cid, "How many cups must I sell to break even at 120 a cup and 45 cost?"
    )

    stored = memory_of(client, sid)
    assert stored["idea"]["value"] == "open a cafe" and stored["idea"]["version"] == 1
    assert client.get(f"/api/v1/startups/{sid}/memory-changes").json() == []
    assert not [e for e in events if e["type"] == "proposals"]


def test_a_what_if_does_not_overwrite_a_budget(client, use_model):
    sid, cid = start(
        client, use_model, first=fact("budget_inr", "3 lakh", "I have 3 lakh")
    )
    next_turn(use_model, [fact("budget_inr", "10 lakh", "my budget were 10 lakh")])
    events = say(client, cid, "What if my budget were 10 lakh?")

    assert memory_of(client, sid)["budget_inr"]["value"] == "300000"
    assert client.get(f"/api/v1/startups/{sid}/memory-changes").json() == []
    assert not [e for e in events if e["type"] == "memory"]


def test_a_plain_conflicting_statement_is_held_not_applied(client, use_model):
    sid, cid = start(client, use_model)
    model = next_turn(
        use_model, [fact("idea", "run a tutoring centre", "run a tutoring centre")]
    )
    events = say(client, cid, "We will run a tutoring centre.")

    assert memory_of(client, sid)["idea"]["value"] == "open a cafe"
    held = client.get(f"/api/v1/startups/{sid}/memory-changes").json()
    assert len(held) == 1
    assert held[0]["proposed_value"] == "run a tutoring centre"
    assert held[0]["current_value"] == "open a cafe"
    proposals = next(e for e in events if e["type"] == "proposals")["items"]
    assert proposals[0]["key"] == "idea"
    note = next(e for e in events if e["type"] == "note")["text"]
    assert "kept idea as 'open a cafe'" in note
    system = model.stream_calls[0][0][0]["content"]
    assert "NOT SAVED" in system and "run a tutoring centre" in system
    # What the model is shown as the idea is still the cafe.
    assert "- idea: open a cafe [you said]" in system


def test_applying_a_held_change_creates_a_confirmed_version_with_history(
    client, use_model
):
    sid, cid = start(client, use_model)
    next_turn(
        use_model, [fact("idea", "run a tutoring centre", "run a tutoring centre")]
    )
    say(client, cid, "We will run a tutoring centre.")
    pid = client.get(f"/api/v1/startups/{sid}/memory-changes").json()[0]["id"]

    applied = client.post(f"/api/v1/startups/{sid}/memory-changes/{pid}/apply")
    assert applied.status_code == 200
    body = applied.json()
    assert body["value"] == "run a tutoring centre"
    assert body["provenance"] == "confirmed" and body["version"] == 2
    history = client.get(f"/api/v1/startups/{sid}/memory/idea/history").json()
    assert [h["value"] for h in history] == ["run a tutoring centre", "open a cafe"]
    assert client.get(f"/api/v1/startups/{sid}/memory-changes").json() == []
    # It cannot be applied twice.
    again = client.post(f"/api/v1/startups/{sid}/memory-changes/{pid}/apply")
    assert again.status_code == 409


def test_dismissing_keeps_the_current_value_and_clears_the_question(client, use_model):
    sid, cid = start(client, use_model)
    next_turn(
        use_model, [fact("idea", "run a tutoring centre", "run a tutoring centre")]
    )
    say(client, cid, "We will run a tutoring centre.")
    pid = client.get(f"/api/v1/startups/{sid}/memory-changes").json()[0]["id"]
    assert (
        client.post(f"/api/v1/startups/{sid}/memory-changes/{pid}/dismiss").status_code
        == 204
    )
    assert memory_of(client, sid)["idea"]["value"] == "open a cafe"
    assert client.get(f"/api/v1/startups/{sid}/memory-changes").json() == []


def test_an_explicit_correction_is_applied_at_once_and_versioned(client, use_model):
    sid, cid = start(client, use_model)
    next_turn(use_model, [fact("idea", "open a bakery", "I'm opening a bakery")])
    events = say(client, cid, "Actually, I'm opening a bakery instead.")

    assert memory_of(client, sid)["idea"]["value"] == "open a bakery"
    assert memory_of(client, sid)["idea"]["version"] == 2
    assert client.get(f"/api/v1/startups/{sid}/memory-changes").json() == []
    adapt = next(e for e in events if e.get("name") == "adapt")
    assert "idea: open a cafe -> open a bakery" in adapt["detail"]


def test_repeated_corrections_keep_every_version(client, use_model):
    sid, cid = start(
        client, use_model, first=fact("budget_inr", "3 lakh", "I have 3 lakh")
    )
    for amount, quote in (
        ("4 lakh", "budget is 4 lakh"),
        ("5 lakh", "budget is 5 lakh"),
    ):
        next_turn(use_model, [fact("budget_inr", amount, quote)])
        say(client, cid, f"Actually my {quote}.")
    history = client.get(f"/api/v1/startups/{sid}/memory/budget_inr/history").json()
    assert [h["value"] for h in history] == ["500000", "400000", "300000"]


def test_a_correction_may_replace_a_confirmed_fact_but_a_statement_may_not(
    client, use_model
):
    sid, cid = start(client, use_model)
    client.post(f"/api/v1/startups/{sid}/memory/idea/confirm")
    assert memory_of(client, sid)["idea"]["provenance"] == "confirmed"

    next_turn(use_model, [fact("idea", "run a gym", "run a gym")])
    say(client, cid, "We will run a gym.")
    assert memory_of(client, sid)["idea"]["value"] == "open a cafe"
    assert len(client.get(f"/api/v1/startups/{sid}/memory-changes").json()) == 1

    next_turn(use_model, [fact("idea", "run a gym", "run a gym")])
    say(client, cid, "Sorry, I meant that we will run a gym.")
    assert memory_of(client, sid)["idea"]["value"] == "run a gym"
    assert memory_of(client, sid)["idea"]["provenance"] == "user_provided"


def test_adding_detail_to_the_same_idea_is_a_refinement_not_a_conflict(
    client, use_model
):
    sid, cid = start(client, use_model)
    next_turn(
        use_model,
        [fact("idea", "open a cafe near a college", "open a cafe near a college")],
    )
    say(client, cid, "We will open a cafe near a college.")
    assert memory_of(client, sid)["idea"]["value"] == "open a cafe near a college"
    assert client.get(f"/api/v1/startups/{sid}/memory-changes").json() == []


def test_amounts_are_never_treated_as_refinements(client, use_model):
    sid, cid = start(
        client, use_model, first=fact("budget_inr", "3 lakh", "I have 3 lakh")
    )
    next_turn(use_model, [fact("budget_inr", "30 lakh", "I have 30 lakh")])
    say(client, cid, "I have 30 lakh.")
    assert memory_of(client, sid)["budget_inr"]["value"] == "300000"
    held = client.get(f"/api/v1/startups/{sid}/memory-changes").json()
    assert held[0]["proposed_value"] == "3000000"


def test_less_important_topics_update_directly(client, use_model):
    sid, cid = start(client, use_model, first=fact("rent_inr", "25k", "rent is 25k"))
    next_turn(use_model, [fact("rent_inr", "30k", "rent is 30k")])
    say(client, cid, "The rent is 30k now.")
    assert memory_of(client, sid)["rent_inr"]["value"] == "30000"


def test_the_same_proposal_is_not_asked_twice_and_a_newer_one_replaces_it(
    client, use_model
):
    sid, cid = start(client, use_model)
    for value in ("run a gym", "run a gym", "run a salon"):
        next_turn(use_model, [fact("idea", value, value)])
        say(client, cid, f"We will {value}.")
    held = client.get(f"/api/v1/startups/{sid}/memory-changes").json()
    assert [h["proposed_value"] for h in held] == ["run a salon"]


def test_a_stale_proposal_cannot_undo_a_newer_edit(client, use_model):
    sid, cid = start(client, use_model)
    next_turn(use_model, [fact("idea", "run a gym", "run a gym")])
    say(client, cid, "We will run a gym.")
    pid = client.get(f"/api/v1/startups/{sid}/memory-changes").json()[0]["id"]
    client.put(
        f"/api/v1/startups/{sid}/memory/idea", json={"value": "open a juice bar"}
    )
    stale = client.post(f"/api/v1/startups/{sid}/memory-changes/{pid}/apply")
    assert stale.status_code == 409
    assert memory_of(client, sid)["idea"]["value"] == "open a juice bar"


def test_restoring_an_earlier_version_rolls_back_without_rewriting_history(
    client, use_model
):
    sid, cid = start(client, use_model)
    client.put(f"/api/v1/startups/{sid}/memory/idea", json={"value": "open a bakery"})
    restored = client.post(f"/api/v1/startups/{sid}/memory/idea/restore/1")
    assert restored.status_code == 200
    body = restored.json()
    assert body["value"] == "open a cafe" and body["version"] == 3
    assert body["source"] == "restored from version 1"
    history = client.get(f"/api/v1/startups/{sid}/memory/idea/history").json()
    assert [h["version"] for h in history] == [3, 2, 1]
    assert (
        client.post(f"/api/v1/startups/{sid}/memory/idea/restore/9").status_code == 404
    )


def test_each_venture_has_its_own_memory_and_held_changes(client, use_model):
    sid_a, cid_a = start(client, use_model)
    sid_b, _ = start(client, use_model, first=fact("idea", "sell saris", "sell saris"))
    next_turn(use_model, [fact("idea", "run a gym", "run a gym")])
    say(client, cid_a, "We will run a gym.")
    assert len(client.get(f"/api/v1/startups/{sid_a}/memory-changes").json()) == 1
    assert client.get(f"/api/v1/startups/{sid_b}/memory-changes").json() == []
    assert memory_of(client, sid_b)["idea"]["value"] == "sell saris"


def test_only_editors_decide_and_strangers_see_nothing(
    client, make_user_client, use_model
):
    sid, cid = start(client, use_model)
    next_turn(use_model, [fact("idea", "run a gym", "run a gym")])
    say(client, cid, "We will run a gym.")
    pid = client.get(f"/api/v1/startups/{sid}/memory-changes").json()[0]["id"]

    viewer = make_user_client("viewer@example.com")
    assert share(client, sid, "viewer@example.com", "viewer").status_code in (200, 201)
    assert len(viewer.get(f"/api/v1/startups/{sid}/memory-changes").json()) == 1
    assert (
        viewer.post(f"/api/v1/startups/{sid}/memory-changes/{pid}/apply").status_code
        == 403
    )
    assert (
        viewer.post(f"/api/v1/startups/{sid}/memory-changes/{pid}/dismiss").status_code
        == 403
    )
    assert (
        viewer.post(f"/api/v1/startups/{sid}/memory/idea/restore/1").status_code == 403
    )

    stranger = make_user_client("stranger@example.com")
    assert stranger.get(f"/api/v1/startups/{sid}/memory-changes").status_code == 404
    assert (
        stranger.post(f"/api/v1/startups/{sid}/memory-changes/{pid}/apply").status_code
        == 404
    )
    # A change id from one venture does not work through another venture the caller owns.
    other = venture(client)
    assert (
        client.post(f"/api/v1/startups/{other}/memory-changes/{pid}/apply").status_code
        == 404
    )


def test_deleting_an_item_also_removes_its_held_change_and_export_lists_changes(
    client, db_session, use_model
):
    sid, cid = start(client, use_model)
    next_turn(use_model, [fact("idea", "run a gym", "run a gym")])
    say(client, cid, "We will run a gym.")
    exported = client.get(f"/api/v1/startups/{sid}/export").json()
    assert [c["proposed_value"] for c in exported["memory_changes"]] == ["run a gym"]
    assert client.delete(f"/api/v1/startups/{sid}/memory/idea").status_code == 204
    assert db_session.scalars(select(FactProposal)).all() == []


def test_a_budget_joined_to_a_cost_in_one_quote_is_still_a_budget():
    from app.assistant.extraction import _is_about_budget

    assert _is_about_budget(
        "I have 3 lakh and rent is about 25000 a month", None, False
    )
    assert _is_about_budget("I'm putting in 6 lakh", None, False)
    assert _is_about_budget("We've put aside 7 lakh and rent is 48000", None, False)
    assert not _is_about_budget("rent is about 25000 a month", None, False)
    assert not _is_about_budget("rent is 25000 and utilities are 5000", None, False)


def test_the_write_itself_refuses_what_the_person_asked_to_keep_out(client, db_session):
    """Whatever a tool or a model answer asks for, the last step before the database says no."""
    startup_id = uuid.UUID(venture(client))

    def write(key, quote):
        return memory.write_fact(
            db_session,
            startup_id,
            key,
            "5",
            provenance="user_provided",
            quote=quote,
        )

    memory.set_turn_text(
        db_session, "I have 2 lakh. What if I charged 499? Don't save that."
    )
    with pytest.raises(memory.InvalidMemory):
        write("price_inr", "I charged 499")
    with pytest.raises(memory.InvalidMemory):
        write("price_inr", None)
    assert write("budget_inr", "I have 2 lakh").changed

    memory.set_turn_text(db_session, None)
    assert write("price_inr", "I charged 499").changed


def test_an_order_to_the_assistant_is_not_the_business_idea():
    for order in ("Mock up a simple ordering app", "add one more display cabinet"):
        assert policy.is_order(order)
    for idea in (
        "a bakery in Adyar",
        "I want to open a cafe",
        "Design studio for homes",
    ):
        assert not policy.is_order(idea)


def test_searching_near_a_place_does_not_move_the_venture():
    def searching(text):
        return policy.is_place_search(intent.clauses(text)[0])

    assert searching("cake shops near Ballard Street")
    assert searching("Find pharmacies around Anna Nagar")
    for stated in (
        "My shop is near Ballard Street",
        "We will open near Anna Nagar",
        "The shop is close to the station",
    ):
        assert not searching(stated)
