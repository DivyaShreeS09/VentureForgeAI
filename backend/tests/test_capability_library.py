from app.ml.capability_library import classify_capabilities, get_capabilities_for_domain
from app.ml.positioning_taxonomy import POSITIONING_TAXONOMY


def _ids(bucket: list[dict]) -> list[str]:
    return [c["id"] for c in bucket]


def test_deterministic_fallback_supports_every_controlled_domain():
    for domain in POSITIONING_TAXONOMY:
        capabilities = get_capabilities_for_domain(domain)
        assert capabilities, (
            f"domain {domain!r} has no capability library entry or fallback"
        )


def test_unknown_domain_falls_back_to_generic_capabilities():
    capabilities = get_capabilities_for_domain("Not A Real Domain")
    assert capabilities == get_capabilities_for_domain(None)


def test_campus_resource_monitoring_classifies_real_time_monitoring_as_present():
    description = (
        "An autonomous system that monitors electricity, water, and occupancy across a campus or "
        "hotel and flags waste in real time."
    )
    result = classify_capabilities(
        description, "Smart Facilities Technology", is_low_confidence=False
    )
    assert "real_time_utility_monitoring" in _ids(result["present_capabilities"])
    assert len(result["recommended_capabilities"]) >= 1
    # "flags waste in real time" also matches anomaly_alerting's own concepts, so its dependents
    # (predictive_maintenance, automated_hvac_control) are eligible here, not premature — but a
    # capability appearing in *any* bucket must never appear in more than one bucket.
    all_ids = (
        _ids(result["present_capabilities"])
        + _ids(result["recommended_capabilities"])
        + _ids(result["premature_capabilities"])
        + _ids(result["not_relevant_capabilities"])
    )
    assert len(all_ids) == len(set(all_ids))


def test_diabetic_foot_platform_recommends_clinician_review_before_autonomous_diagnosis():
    description = "An AI platform for early diabetic-foot risk detection."
    result = classify_capabilities(
        description, "HealthTech Diagnostics", is_low_confidence=False
    )
    assert "risk_flagging" in _ids(result["present_capabilities"])
    recommended_ids = set(_ids(result["recommended_capabilities"]))
    assert "clinician_review_workflow" in recommended_ids
    assert "autonomous_diagnosis" in _ids(result["premature_capabilities"])
    assert "autonomous_diagnosis" not in recommended_ids


def test_restaurant_inventory_recommends_pos_integration_only_after_manual_logging_present():
    description = (
        "Software that helps small restaurants track inventory and reduce food waste."
    )
    result = classify_capabilities(
        description, "Restaurant Operations Technology", is_low_confidence=False
    )
    present_ids = set(_ids(result["present_capabilities"]))
    assert "manual_inventory_logging" in present_ids
    assert "waste_tracking" in present_ids
    # pos_integration's only prerequisite (manual_inventory_logging) is present, so it must be
    # eligible (recommended or not_relevant), never premature.
    assert "pos_integration" not in _ids(result["premature_capabilities"])
    assert "automated_reorder_suggestions" in _ids(result["premature_capabilities"])


def test_premature_capability_reason_uses_human_labels_not_raw_ids():
    """Cross-Business Intelligence Audit regression: the "premature" reason sentence used to join
    `Capability.prerequisites` directly — a tuple of internal snake_case ids like
    "automated_reorder_suggestions"'s own prerequisites — straight into founder-facing text (e.g.
    "A great next step once pos_integration is in place..."), a broken-looking code artifact
    caught live for a home-bakery scenario ("core_workflow_prototype", "user_feedback_collection").
    Every premature capability's reason must read in plain language."""
    description = (
        "Software that helps small restaurants track inventory and reduce food waste."
    )
    result = classify_capabilities(
        description, "Restaurant Operations Technology", is_low_confidence=False
    )
    premature = {c["id"]: c for c in result["premature_capabilities"]}
    assert "automated_reorder_suggestions" in premature
    reason = premature["automated_reorder_suggestions"]["reason"]
    assert "_" not in reason


def test_student_marketplace_recommends_only_relevant_capabilities():
    description = "A marketplace where university students can find teammates for hackathons, projects, and startups."
    result = classify_capabilities(
        description, "Peer Collaboration Marketplaces", is_low_confidence=False
    )
    present_ids = set(_ids(result["present_capabilities"]))
    assert "profile_and_skill_matching" in present_ids
    assert "single_event_pilot_mode" in present_ids
    assert "payments_and_monetization" in _ids(result["premature_capabilities"])


def test_vague_productivity_idea_keeps_recommendations_minimal():
    description = "An app for helping people be more productive."
    result = classify_capabilities(
        description, "General Consumer App", is_low_confidence=True
    )
    assert len(result["recommended_capabilities"]) <= 1


def test_present_capabilities_are_never_recommended_again():
    description = (
        "Software that helps small restaurants track inventory and reduce food waste."
    )
    result = classify_capabilities(
        description, "Restaurant Operations Technology", is_low_confidence=False
    )
    present_ids = set(_ids(result["present_capabilities"]))
    recommended_ids = set(_ids(result["recommended_capabilities"]))
    assert present_ids.isdisjoint(recommended_ids)


def test_confidently_physical_business_gets_no_software_capability_suggestions():
    """Expo Acceptance Pass regression: a restaurant near a college — and, separately, any
    campus-flavored SaaS idea — both resolve `primary_domain` toward a campus/marketplace label
    (the same context-word dilution business_archetype.py exists to route around), which
    previously surfaced marketplace software features ("In-App Messaging", "Payments &
    Monetization") as literal "do this first" advice to a founder who is opening a physical
    restaurant, not building software. A confidently physical business_archetype must suppress the
    entire software-capability model rather than show the wrong domain's feature list."""
    description = (
        "I want to start a small restaurant near my college with a limited budget."
    )
    physical_archetype = {
        "archetype": "restaurant_food_beverage",
        "confidence": 0.9,
        "is_uncertain": False,
        "physical_operations": True,
    }
    # Even though "college" would otherwise dilute primary_domain toward a marketplace/campus
    # label (simulated here directly), the confident physical archetype must win.
    result = classify_capabilities(
        description,
        "Peer Collaboration Marketplaces",
        is_low_confidence=False,
        business_archetype=physical_archetype,
    )
    assert result == {
        "present_capabilities": [],
        "recommended_capabilities": [],
        "premature_capabilities": [],
        "not_relevant_capabilities": [],
    }


def test_digital_archetype_keeps_normal_capability_classification():
    """The suppression must be specific to confidently physical businesses — a real SaaS venture
    must keep getting real capability guidance, never silently suppressed."""
    description = (
        "Software that helps small restaurants track inventory and reduce food waste."
    )
    digital_archetype = {
        "archetype": "software_saas",
        "confidence": 0.9,
        "is_uncertain": False,
        "physical_operations": False,
    }
    result = classify_capabilities(
        description,
        "Restaurant Operations Technology",
        is_low_confidence=False,
        business_archetype=digital_archetype,
    )
    assert result["present_capabilities"] or result["recommended_capabilities"]


def test_low_confidence_domain_positioning_suppresses_both_recommended_and_premature_capabilities():
    """Expo Acceptance Pass, Priority 2 regression: "I want to build an AI-powered platform that
    helps college students..." resolves primary_domain to "Campus & Student Services" at
    confidence 0.24 (is_low_confidence=True, matched only on generic words "college"/"students"),
    pulling in a peer-marketplace-flavored capability set wrong for a study-scheduling AI product.
    Previously `recommended` was capped to 1 item but `premature` was shown in full regardless of
    confidence, surfacing "Not yet — In-App Messaging would be premature right now" as literal
    top-priority advice built on a domain match the system itself already flags as unreliable."""
    description = (
        "I want to build an AI-powered platform that helps college students organize study "
        "schedules and get personalized tutoring recommendations."
    )
    result = classify_capabilities(
        description, "Campus & Student Services", is_low_confidence=True
    )
    assert result["recommended_capabilities"] == []
    assert result["premature_capabilities"] == []


def test_low_confidence_health_domain_still_surfaces_regulatory_considerations():
    """Final Integration pass regression: the low-confidence suppression above exists to stop a
    genuinely uncertain domain match from confidently naming a speculative FEATURE to build next
    — it must not also suppress a real regulatory/compliance flag for an idea that's clearly, if
    imprecisely, in a regulated space. `regulatory_documentation` (no prerequisites, so eligible)
    and `autonomous_diagnosis` (unmet prerequisites, so premature) are marked `always_relevant` in
    the health capability library and must still appear even under is_low_confidence=True, while
    every ordinary (non-always_relevant) capability in this domain stays suppressed exactly as
    before."""
    description = "An app that helps people track a health condition."
    result = classify_capabilities(
        description, "HealthTech Diagnostics", is_low_confidence=True
    )
    assert {c["id"] for c in result["recommended_capabilities"]} == {
        "regulatory_documentation"
    }
    assert {c["id"] for c in result["premature_capabilities"]} == {
        "autonomous_diagnosis"
    }


def test_low_confidence_or_unconfident_physical_signal_does_not_suppress_capabilities():
    description = (
        "Software that helps small restaurants track inventory and reduce food waste."
    )
    uncertain_physical = {
        "archetype": "restaurant_food_beverage",
        "confidence": 0.3,
        "is_uncertain": True,
        "physical_operations": True,
    }
    result = classify_capabilities(
        description,
        "Restaurant Operations Technology",
        is_low_confidence=False,
        business_archetype=uncertain_physical,
    )
    assert result["present_capabilities"] or result["recommended_capabilities"]
