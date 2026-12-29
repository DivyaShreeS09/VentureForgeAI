"""The seven discovery answers: what is accepted, what they mean and what they change."""

import pytest
from app.ai.schemas import VentureReading
from app.analysis import checkup, discovery, nature
from app.analysis.execution import Execution
from app.analysis.market import generate_market_analysis
from app.schemas.discovery import Discovery
from app.schemas.startup import MarketEvidence
from pydantic import ValidationError


def reading(**changes) -> VentureReading:
    base = {
        "label": "A test venture",
        "premises": False,
        "customers_visit": False,
        "place_matters": False,
        "software": False,
    }
    return VentureReading.model_validate({**base, **changes})


@pytest.mark.parametrize(
    "bad",
    [
        {"customers": ["consumers", "unsure"]},
        {"resources": ["nothing", "team"]},
        {"operating": ["online", "premises"]},
        {"goals": ["impact", "impact"]},
        {"venture_type": "service", "venture_types": ["service"]},
        {"budget": {"kind": "unsure", "minimum": 0}},
        {"budget": {"kind": "range", "minimum": 50000, "maximum": 10000}},
        {"budget": {"kind": "amount", "minimum": 5000, "maximum": 6000}},
        {"venture_type": "bakery"},
    ],
)
def test_contradictory_answers_are_refused(bad):
    with pytest.raises(ValidationError):
        Discovery.model_validate(bad)


def test_an_undecided_answer_is_neither_zero_nor_a_requirement():
    d = Discovery.model_validate(
        {
            "venture_type": "unsure",
            "customers": ["unsure"],
            "operating": ["unsure"],
            "budget": {"kind": "unsure"},
            "resources": ["unsure"],
        }
    )
    assert discovery.evidence(d)["available_capital_amount"] is None
    assert discovery.facts(d) == {}
    assert {a["standing"] for a in discovery.answers(d)} == {"open"}
    assert discovery.merge_needs(d, None) is None


@pytest.mark.parametrize(
    ("budget", "figure", "words"),
    [
        ({"kind": "none"}, 0, "no initial budget; exploring free options"),
        ({"kind": "range", "minimum": 0, "maximum": 10000}, 0, "under ₹10,000"),
        (
            {"kind": "range", "minimum": 50000, "maximum": 200000},
            50000,
            "₹50,000 to ₹2 lakh",
        ),
        ({"kind": "range", "minimum": 10000000}, 10000000, "above ₹1 crore"),
        (
            {"kind": "amount", "minimum": 7500, "maximum": 7500, "currency": "USD"},
            7500,
            "USD 7,500",
        ),
        (
            {"kind": "flexible"},
            None,
            "flexible, depending on what the plan turns out to need",
        ),
    ],
)
def test_a_budget_keeps_its_bounds_and_its_words(budget, figure, words):
    d = Discovery.model_validate({"budget": budget})
    # A budget is never recorded as money in hand.
    assert discovery.evidence(d)["available_capital_amount"] is None
    said = discovery.stated_budget({"discovery": d.model_dump()})
    assert said["low"] == figure and said["available"] is None
    assert discovery.budget_text(d.budget) == words


def test_a_budget_range_is_never_reported_as_money_the_founder_has():
    d = Discovery.model_validate(
        {"budget": {"kind": "range", "minimum": 1500000, "maximum": 2500000}}
    )
    # Ventures saved before this rule still hold the low end as capital: the answer wins.
    stored = {"discovery": d.model_dump(), "available_capital_amount": 1500000}
    found = generate_market_analysis(None, {}, stored)
    assert found["available_capital_amount"] is None
    assert "₹15 lakh to ₹25 lakh" in found["capital_context"]
    assert "not money" in found["capital_context"]
    assert "at this budget" in found["capital_guidance"].lower()


def test_a_proposed_customer_group_is_an_assumption_until_the_venture_sells():
    def standing(stage):
        d = Discovery.model_validate({"stage": stage, "customers": ["consumers"]})
        return next(
            a["standing"] for a in discovery.answers(d) if a["topic"] == "Customers"
        )

    assert standing("idea") == "assumption" and standing("operating") == "confirmed"


def test_knowing_investors_is_not_funding():
    d = Discovery.model_validate({"resources": ["investors"]})
    assert "no funding is secured" in discovery.facts(d)["resources"]
    assert "budget_inr" not in discovery.facts(d)


def test_older_ventures_have_no_answers_and_still_load():
    old = MarketEvidence.model_validate({"startup_stage": "Building"})
    assert old.discovery is None and old.startup_stage == "Building"


def test_an_online_venture_is_not_given_premises():
    d = Discovery.model_validate(
        {"venture_type": "digital_product", "operating": ["online"]}
    )
    found = nature.describe("anything", {"discovery": d.model_dump()}, reading())
    assert found["needs"] == {
        "location": False,
        "space": False,
        "product": False,
        "software": True,
        "procurement": False,
    }


def test_a_hybrid_can_need_every_studio():
    d = Discovery.model_validate(
        {
            "venture_type": "combination",
            "venture_types": [
                "physical_business",
                "physical_product",
                "digital_product",
            ],
        }
    )
    needs = discovery.merge_needs(d, None)
    assert needs["space"] and needs["product"] and needs["software"]


def test_an_idea_no_keyword_knows_is_still_read():
    idea = "Drones that pollinate greenhouse crops, rented by the week"
    read = reading(place_matters=True, must_buy="drones and batteries")
    found = nature.describe(idea, None, read)
    assert found["needs"]["procurement"] and not found["needs"]["space"]
    assert found["recurring_revenue_assumption_appropriate"] is False
    assert nature.workspaces(found) == [*nature.ALWAYS, "location", "procurement"]


def test_nothing_is_recommended_when_nothing_is_known():
    found = nature.describe("Something quite new that nobody has tried")
    assert nature.workspaces(found) == []


def _create(client, **answers):
    body = {
        "name": "Trial",
        "description": "A new kind of thing that people could use",
        "market_evidence": {"discovery": answers},
    }
    made = client.post("/api/v1/startups", json=body)
    assert made.status_code == 201, made.text
    return made.json()["id"]


def test_changing_the_answers_changes_what_is_recommended(client):
    startup = _create(
        client,
        venture_type="digital_product",
        operating=["online"],
        coverage="nationwide",
        priorities=["build"],
        budget={"kind": "range", "minimum": 10000, "maximum": 50000},
    )
    first = client.get(f"/api/v1/startups/{startup}/guide").json()
    assert "software" in first["workspaces"] and "space" not in first["workspaces"]
    # Only matched to a broad trade by its words, so no search topic is offered.
    assert first["topic"] is None
    assert "studio=software" in first["next_steps"][0]["to"]
    areas = [
        c["area"]
        for c in client.get(f"/api/v1/startups/{startup}/checkup").json()["checks"]
    ]
    assert "Procurement" not in areas

    changed = client.put(
        f"/api/v1/startups/{startup}",
        json={
            "name": "Trial",
            "description": "A new kind of thing that people could use",
            "discovery": {
                "venture_type": "physical_business",
                "operating": ["premises"],
                "location_need": "in_mind",
                "locations": [{"label": "T. Nagar, Chennai"}],
                "priorities": ["find_partners"],
            },
        },
    )
    assert changed.status_code == 200, changed.text
    second = client.get(f"/api/v1/startups/{startup}/guide").json()
    assert {"space", "location", "procurement"} <= set(second["workspaces"])
    assert second["next_steps"][0]["to"] == "/network?kind=collaboration"
    memory = {
        f["key"]: f["value"]
        for f in client.get(f"/api/v1/startups/{startup}/memory").json()
    }
    assert memory["location"] == "T. Nagar, Chennai"
    assert "startup_budget" not in memory  # no longer answered


def test_finished_work_is_not_suggested_again(client):
    startup = _create(client, priorities=["evaluate_costs", "launch"])

    def titles():
        guide = client.get(f"/api/v1/startups/{startup}/guide").json()
        return [step["title"] for step in guide["next_steps"]]

    assert titles() == ["Work out what it costs", "Build your launch plan"]
    saved = client.put(
        f"/api/v1/startups/{startup}/finance", json={"inputs": {"opening_cash": 5000}}
    )
    assert saved.status_code == 200, saved.text
    assert titles() == ["Build your launch plan"]


def test_a_fact_corrected_elsewhere_survives_saving_the_same_answers(client):
    answers = {
        "operating": ["premises"],
        "location_need": "in_mind",
        "locations": [{"label": "Pune"}],
    }
    startup = _create(client, **answers)
    client.put(f"/api/v1/startups/{startup}/memory/location", json={"value": "Nashik"})
    client.put(
        f"/api/v1/startups/{startup}",
        json={"name": "T", "description": "Long enough text", "discovery": answers},
    )
    memory = client.get(f"/api/v1/startups/{startup}/memory").json()
    assert next(f["value"] for f in memory if f["key"] == "location") == "Nashik"


def test_the_checkup_sets_the_plan_against_the_budget_given():
    budget = Discovery.model_validate(
        {"budget": {"kind": "range", "minimum": 50000, "maximum": 200000}}
    ).budget
    result = {"missing_inputs": [], "capital": {"total": 350000}}
    row = checkup._budget_check(result, budget)[0]
    assert row["status"] == "watch" and "₹2 lakh" in row["found"]
    result["capital"]["total"] = 150000
    assert checkup._budget_check(result, budget)[0]["status"] == "ok"
    assert Execution().tasks == []


def test_only_a_walk_in_place_gets_the_shop_questions():
    def track(kind, **fields):
        seen = reading(kind=kind, premises=True, customers_visit=True, **fields)
        return nature.describe("An idea", {}, seen)["question_track"]

    assert track("physical_local_business") == "physical_local"
    assert track("retail_ecommerce") == "physical_local"
    assert track("manufacturing_hardware", physical_goods="makes") == "general"
    assert track("other") == "general"


def test_no_revenue_figure_without_the_founders_own_numbers():
    from app.analysis.mentor_synthesis import _summarize_revenue
    from app.ml.revenue_scenario import estimate_revenue_scenario

    text = _summarize_revenue(estimate_revenue_scenario(None, None, None, None))
    assert "no revenue figure" in text and "₹" not in text


def test_growth_advice_follows_the_kind_of_venture():
    from app.analysis.strategic_opportunity import _growth_kind

    def kind(archetype, track):
        return _growth_kind(
            {"archetype": archetype, "question_track": track, "confidence": 0.9}
        )

    assert kind("manufacturing_hardware", "general") == "manufacturing"
    assert kind("other", "general") == "general"
    assert kind("software_saas", "digital") == "digital"


def test_a_keyword_inside_another_word_is_not_a_signal():
    from app.analysis.founder_intelligence import build_moat_intelligence

    found = build_moat_intelligence("Home visits by physiotherapists", {}, None, None)
    assert "mentions: api" not in str(found)


def test_places_being_compared_and_reach_read_naturally():
    found = discovery.evidence(
        Discovery(
            venture_type="physical_business",
            stage="idea",
            customers=["consumers"],
            operating=["premises"],
            location_need="comparing",
            locations=[{"label": "RS Puram"}, {"label": "Race Course"}],
            coverage="local",
        )
    )
    assert found["geography"] == "RS Puram; Race Course"
    assert discovery.place_in_words("My city") == "your city"
    assert discovery.place_in_words("Madurai") == "Madurai"


def test_cooked_food_is_not_a_product_to_draw():
    def draws(kind, sells):
        seen = reading(kind=kind, sells=sells, physical_goods="makes", premises=True)
        return nature.describe("An idea", {}, seen)["needs"]["product"]

    assert not draws("physical_local_business", "Potted plants and coffee")
    assert not draws("manufacturing_hardware", "Customised baked goods made to order")
    assert draws("manufacturing_hardware", "Indoor garden towers")


def test_someone_who_makes_a_product_is_sent_to_the_product_studio(client):
    """From an audit: a solar bench was told to lay out a space, because it has a workshop."""
    made = _create(
        client,
        venture_type="physical_product",
        operating=["manufacturing", "premises"],
        priorities=["design"],
    )
    guide = client.get(f"/api/v1/startups/{made}/guide").json()
    assert "space" in guide["workspaces"]  # still there to use for the workshop
    steps = [s["to"] for s in guide["next_steps"]]
    assert any("studio=product" in s for s in steps)
    assert not any("studio=space" in s for s in steps)
