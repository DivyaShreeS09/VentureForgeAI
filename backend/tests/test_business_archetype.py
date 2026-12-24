"""Idea-to-Business Cross-Business Intelligence Regression Audit.

Focused tests for app.ml.business_archetype — previously had zero dedicated test coverage despite
being the module that fixes the confirmed restaurant/education misclassification defect. Covers
the specific adversarial and regression cases found during the live cross-business audit.
"""

from app.ml.business_archetype import (
    apply_founder_declared_type,
    detect_business_archetype,
    question_track_for,
)


def test_restaurant_near_college_detected_as_physical_food_business():
    result = detect_business_archetype(
        "I want to start a small affordable restaurant near my college that serves hygienic meals, "
        "snacks and beverages to students. I am currently at the idea stage and have not rented a "
        "location or raised funding yet."
    )
    assert result["archetype"] == "restaurant_food_beverage"
    assert result["confidence"] >= 0.6
    assert result["is_uncertain"] is False
    assert result["physical_operations"] is True


def test_software_for_restaurants_is_not_misread_as_a_physical_restaurant():
    """Adversarial case: mentioning 'restaurant' as the software's target customer must not be
    treated as the founder opening a physical restaurant."""
    result = detect_business_archetype(
        "I want to create software for restaurants that helps them predict food demand and reduce "
        "waste."
    )
    assert result["archetype"] != "restaurant_food_beverage"


def test_fresh_juice_business_without_shop_bar_stall_wording_still_detected():
    """Venture Understanding pass regression: a founder describing this in completely natural
    words ("I sell fresh juices") — never saying "juice shop/bar/stall" — must still resolve to
    the food & beverage archetype. Confirmed live via the full pipeline: this exact phrasing
    previously fell through to the generic 'other'/general track."""
    result = detect_business_archetype(
        "I want to sell fresh juices to college students near my college. I need help finding customers."
    )
    assert result["archetype"] == "restaurant_food_beverage"
    assert result["physical_operations"] is True


def test_mobile_repair_service_without_shop_wording_still_detected():
    """A repair/handyman business that comes to the customer's home has no shop at all — must not
    require the word "shop" to be recognized."""
    result = detect_business_archetype(
        "A phone and appliance repair service that comes to the customer's home."
    )
    assert result["archetype"] == "physical_local_business"


def test_physical_cafe_using_ai_is_not_misread_as_enterprise_ai_software():
    """Adversarial case: mentioning 'AI' inside a physical business description must not hijack
    the archetype toward software."""
    result = detect_business_archetype(
        "I want to open a physical cafe that uses AI for inventory prediction."
    )
    assert result["archetype"] == "restaurant_food_beverage"
    assert result["physical_operations"] is True


def test_online_brand_selling_products_to_students_is_ecommerce_not_education():
    """Regression: cross-business audit found this description (realistic D2C phrasing with no
    exact-match keyword in the original retail_ecommerce list) fell through to archetype='other',
    leaving the raw industry classifier's 'education' misread (driven by 'college'/'students') as
    the only signal, with no rescue. Fixed by adding 'online brand' as a keyword."""
    result = detect_business_archetype(
        "I want to start an online brand selling affordable eco-friendly stationery directly to "
        "college students through my own website and social media."
    )
    assert result["archetype"] == "retail_ecommerce"
    assert result["confidence"] >= 0.6
    assert result["is_uncertain"] is False


def test_juice_shop_near_college_detected_as_physical_food_business():
    """Final quality bar (the exact wording the specification
    itself names as the acceptance test): a juice shop must never fall through to archetype='other'
    and let the raw classifier's 'college'/'near my college' context words resurface the original
    restaurant-to-education misclassification defect."""
    result = detect_business_archetype(
        "I want to open a small juice shop near my college with 30,000 rupees."
    )
    assert result["archetype"] == "restaurant_food_beverage"
    assert result["confidence"] >= 0.6
    assert result["is_uncertain"] is False
    assert result["physical_operations"] is True


def test_saas_for_clinics_is_not_misread_as_a_physical_healthcare_service():
    """Cross-Business Intelligence Audit regression: the frontend concatenates the founder's
    target-customer answer into the same `description` string business_archetype scores (see
    NewAnalysisContext.buildDescription). A SaaS scheduling platform "for small clinics" was
    misclassified as archetype='healthcare_service' with physical_operations=True purely because
    "clinic" appeared in the target-customer sentence ("Small clinic front-desk staff and
    administrators") concatenated onto the description — not because the founder is opening a
    clinic. `customer_context` must be excluded from the matched text."""
    description = (
        "I want to build an AI-powered scheduling platform for small clinics that reduces "
        "appointment no-shows and automates reminders. I have only validated the problem through "
        "interviews and have not built the product yet. Small clinic front-desk staff and "
        "administrators Validating"
    )
    customer_context = "Small clinic front-desk staff and administrators"

    without_context = detect_business_archetype(description)
    assert (
        without_context["archetype"] == "healthcare_service"
    )  # documents the reproduced defect

    with_context = detect_business_archetype(description, customer_context)
    assert with_context["archetype"] != "healthcare_service"
    assert with_context["physical_operations"] is False


def test_autonomous_robot_detected_as_manufacturing_hardware():
    """Founder Value & Output Quality Red Team Audit regression: a physical hardware/robotics
    founder describing their product with "robot"/"robotics"/"drone" (common, realistic phrasing)
    previously matched none of manufacturing_hardware's keywords (which required literal
    "manufacturing"/"factory"/"circuit board"/etc.), so the archetype fell through to 'other'. This
    silently gave a hardware startup software-flavored stage labels ("Pilot -> Revenue" instead of
    physical-track labels), capital guidance ("prioritize the smallest real test... before
    committing"), and a nonsensical revenue-defaults reason ("Industrial/B2B hardware-adjacent
    software is often priced per site/facility") for a company building the physical hardware
    itself, not software."""
    result = detect_business_archetype(
        "I want to build a low-cost autonomous robot that helps small farmers with precision "
        "weeding, reducing the need for manual labor and herbicides."
    )
    assert result["archetype"] == "manufacturing_hardware"
    assert result["confidence"] >= 0.6
    assert result["is_uncertain"] is False
    assert result["physical_operations"] is True


def test_customer_context_stripping_does_not_remove_genuine_business_evidence():
    """The exclusion must only remove the customer-descriptor substring, not silently blank out
    real business-identity evidence that happens to share a word with it."""
    description = "I want to open a small restaurant near my college. College students near campus."
    customer_context = "College students near campus"
    result = detect_business_archetype(description, customer_context)
    assert result["archetype"] == "restaurant_food_beverage"
    assert result["confidence"] >= 0.6


def test_last_mile_delivery_service_detected_as_logistics():
    result = detect_business_archetype(
        "A last-mile delivery service optimizing local courier routes for small businesses in a city."
    )
    assert result["archetype"] == "logistics_delivery"


def test_consumer_app_description_resolves_to_software_saas_not_other():
    """A real, live-confirmed regression: an ordinary
    consumer app description ("a fitness tracking app for people who work out at home", the exact
    H_mvp_digital demo scenario in test_demo_scenarios.py) fell through to `other`/0.0 confidence
    because every software_saas keyword assumed B2B/SaaS phrasing ("SaaS," "web app," "software
    platform") that an ordinary founder describing a consumer app never uses. Confirms the fix
    without weakening the "unambiguous evidence only" rule — these are still multi-word phrases,
    never the bare word "app" alone."""
    fitness_app = detect_business_archetype(
        "I've built a first version of a fitness tracking app for people who work out at home."
    )
    assert fitness_app["archetype"] == "software_saas"
    assert fitness_app["confidence"] > 0.0

    productivity_app = detect_business_archetype(
        "An app for helping people be more productive."
    )
    assert productivity_app["archetype"] == "software_saas"

    telehealth_app = detect_business_archetype(
        "A telehealth app that connects patients with clinicians for remote diagnosis."
    )
    assert telehealth_app["archetype"] == "software_saas"


def test_bare_mention_of_app_does_not_misclassify_a_non_software_business():
    """The fix above must stay narrow: a physical/service business that merely mentions using an
    app (not being one) must not be misclassified as software_saas — only the specific "app for"/
    "app that"/"tracking app"/"mobile application" phrasing patterns are treated as evidence."""
    result = detect_business_archetype(
        "I want to open a small restaurant near my college and use a delivery app to reach customers."
    )
    assert result["archetype"] == "restaurant_food_beverage"


def test_unmatched_description_falls_back_to_other_not_a_guess():
    result = detect_business_archetype(
        "A cybersecurity training platform for small companies."
    )
    assert result["archetype"] == "other"
    assert result["confidence"] == 0.0
    assert result["is_uncertain"] is True
    assert result["key_evidence"] == []


def test_question_track_groups_archetypes_for_adaptive_questionnaire():
    """The adaptive questionnaire branches off this small,
    real, backend-computed grouping — never a second guess made client-side."""
    assert question_track_for("restaurant_food_beverage") == "physical_local"
    assert question_track_for("physical_local_business") == "physical_local"
    assert question_track_for("retail_ecommerce") == "ecommerce"
    assert question_track_for("professional_service") == "service"
    assert question_track_for("software_saas") == "digital"
    assert question_track_for("marketplace") == "digital"
    assert question_track_for("other") == "general"
    assert question_track_for("not_a_real_archetype") == "general"


def test_detect_business_archetype_always_includes_question_track():
    juice_shop = detect_business_archetype(
        "I want to open a small juice shop near my college with 30,000 rupees."
    )
    assert juice_shop["question_track"] == "physical_local"
    unmatched = detect_business_archetype(
        "A cybersecurity training platform for small companies."
    )
    assert unmatched["question_track"] == "general"


def test_founder_declared_business_type_overrides_a_disagreeing_weak_keyword_signal():
    """'do not let a weak raw ML label override the
    explicit founder choice.' A description with no confident keyword match (falls through to
    'other') must still resolve correctly once the founder explicitly says what kind of business
    this is."""
    weak_signal = detect_business_archetype(
        "I want to help people near my college with their daily needs."
    )
    assert weak_signal["archetype"] == "other"
    overridden = apply_founder_declared_type(weak_signal, "restaurant_food")
    assert overridden["archetype"] == "restaurant_food_beverage"
    assert overridden["confidence"] == 1.0
    assert overridden["is_uncertain"] is False
    assert overridden["founder_declared"] is True
    assert overridden["keyword_detected_archetype"] == weak_signal


def test_founder_declared_business_type_overrides_even_a_confident_disagreeing_signal():
    """The founder's own answer always wins outright — never weighed against the automatic
    signal's confidence."""
    confident_restaurant = detect_business_archetype(
        "I want to open a small restaurant near my college."
    )
    assert confident_restaurant["archetype"] == "restaurant_food_beverage"
    overridden = apply_founder_declared_type(confident_restaurant, "software_saas")
    assert overridden["archetype"] == "software_saas"
    assert overridden["founder_declared"] is True


def test_founder_declared_type_none_or_unrecognized_leaves_result_unchanged():
    detected = detect_business_archetype(
        "I want to open a small restaurant near my college."
    )
    assert apply_founder_declared_type(detected, None) == detected
    assert apply_founder_declared_type(detected, "") == detected
    assert apply_founder_declared_type(detected, "other") == detected
    assert apply_founder_declared_type(detected, "not_a_real_value") == detected


def test_ai_study_assistant_detected_as_education_not_left_uncertain():
    """Critical Functional Acceptance Test regression: a live pipeline run found this exact
    description (the "StudyMate AI" acceptance-test venture) matched none of the original education
    keywords ("school", "academy", "curriculum", "classroom", "learning platform", "edtech",
    "online course", "tutoring platform", "e-learning") and fell through to archetype='other' with
    0.0 confidence — even though the raw industry classifier confidently (and correctly) said
    'education' on its own. The archetype layer existing purely to correct the classifier providing
    no corroboration for a genuinely-correct classifier result is a real coverage gap, not a
    hypothetical."""
    result = detect_business_archetype(
        "An AI-powered study assistant platform that helps engineering students understand "
        "difficult subjects, generate practice questions, explain concepts and prepare for "
        "examinations."
    )
    assert result["archetype"] == "education"
    assert result["is_uncertain"] is False
    assert result["confidence"] >= 0.6
    assert result["physical_operations"] is False
    assert result["recurring_revenue_assumption_appropriate"] is True


def test_online_clothing_store_detected_as_retail_ecommerce():
    """Real-scenario regression: this exact
    description matched none of the original retail_ecommerce keywords (the 2-word substring
    "online store" isn't present in "online clothing store" — "clothing" sits between the two
    words) and fell through to archetype='other', 0.0 confidence, for an unambiguously
    retail/e-commerce venture."""
    result = detect_business_archetype(
        "I want to start an online clothing store selling affordable trendy women's clothing "
        "directly through Instagram and my own website."
    )
    assert result["archetype"] == "retail_ecommerce"
    assert result["confidence"] >= 0.6
    assert result["is_uncertain"] is False


def test_online_clothing_business_detected_as_retail_ecommerce():
    """A newer phrasing of the exact
    same regression as test_online_clothing_store_detected_as_retail_ecommerce above — "an online
    clothing business selling affordable fashion to college students across Tamil Nadu" matched
    none of the (then-current) retail_ecommerce keywords either ("clothing business" and
    "affordable fashion" were both absent) and fell through to archetype='other', 0.0 confidence,
    confirmed live during a real 5-scenario Ollama validation run."""
    result = detect_business_archetype(
        "An online clothing business selling affordable fashion to college students across Tamil Nadu."
    )
    assert result["archetype"] == "retail_ecommerce"
    assert result["confidence"] >= 0.6
    assert result["is_uncertain"] is False


def test_b2b_software_tool_for_retailers_detected_as_software_saas():
    """Live-scenario audit: "I want to build a B2B software tool
    that helps small Indian retailers manage inventory and billing" matched none of the original
    software_saas keywords (all consumer/generic SaaS phrasing: "saas", "web app", "dashboard",
    "cloud platform") and fell through to archetype='other', 0.0 confidence — a clear B2B software
    venture receiving zero business-type-aware overrides anywhere downstream."""
    result = detect_business_archetype(
        "I want to build a B2B software tool that helps small Indian retailers manage inventory "
        "and billing."
    )
    assert result["archetype"] == "software_saas"
    assert result["confidence"] >= 0.6
    assert result["is_uncertain"] is False


def test_founder_business_form_question_resolves_the_departmental_store_scenario_correctly():
    """The real localhost bug: a terse idea ("departmental store")
    with a generic customer ("everyone") has no confident keyword match on its own, so it could
    fall through to 'other' or an unrelated domain. The new business-form question's
    "physical_local" answer (see FOUNDER_TYPE_TO_ARCHETYPE) must resolve this correctly and
    outright — a departmental store must never be sent down a software/digital reasoning track."""
    weak_signal = detect_business_archetype("departmental store")
    overridden = apply_founder_declared_type(weak_signal, "physical_local")
    assert overridden["archetype"] == "physical_local_business"
    assert overridden["physical_operations"] is True
    assert overridden["question_track"] == "physical_local"

    # The inverse case from the same master scenario: software that manages departmental stores'
    # inventory must resolve to software/digital, never physical retail procurement reasoning.
    saas_signal = detect_business_archetype(
        "software that helps departmental stores manage inventory"
    )
    saas_overridden = apply_founder_declared_type(saas_signal, "digital_product")
    assert saas_overridden["archetype"] == "software_saas"
    assert saas_overridden["physical_operations"] is False
    assert saas_overridden["question_track"] == "digital"


def test_every_founder_facing_business_type_maps_to_a_real_archetype():
    from app.ml.business_archetype import ARCHETYPES, FOUNDER_TYPE_TO_ARCHETYPE

    for founder_value, archetype_name in FOUNDER_TYPE_TO_ARCHETYPE.items():
        assert archetype_name in ARCHETYPES, (
            f"{founder_value!r} maps to unknown archetype {archetype_name!r}"
        )
