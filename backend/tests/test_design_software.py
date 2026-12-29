import pytest
from app.analysis import design_software as ds


def doc():
    return ds.starter(
        ds.Brief(
            name="Foodly", kind="marketplace", features=["Browse menu", "Track order"]
        )
    )


def codes(d):
    return {i.code for i in ds.check(d)}


def test_starter_is_connected_and_has_no_errors():
    d = doc()
    assert [i for i in ds.check(d) if i.severity == "error"] == []
    assert ds.reachable(d) == {s.id for s in d.screens}
    assert d.start == d.screens[0].id and d.journeys


def test_operations_edit_and_link_screens():
    d = doc()
    out = ds.apply_operations(
        d,
        [
            {"op": "add_screen", "name": "Offers"},
            {
                "op": "add_component",
                "screen": "screen-1",
                "type": "button",
                "text": "Offers",
                "target": "screen-6",
            },
        ],
    )
    assert not out.refused and len(out.applied) == 2
    assert "screen-6" in ds.reachable(out.document)
    assert len(d.screens) == 5  # the original is untouched


def test_bad_operations_are_refused_and_good_ones_still_apply():
    out = ds.apply_operations(
        doc(),
        [
            {
                "op": "link_component",
                "screen": "screen-1",
                "id": "c-1",
                "target": "nowhere",
            },
            {"op": "run_code", "code": "import os"},
            {"op": "rename_screen", "id": "screen-1", "name": "Start"},
        ],
    )
    assert len(out.refused) == 2 and out.applied == ["Renamed the screen to Start."]
    assert out.document.screens[0].name == "Start"


def test_removing_a_screen_clears_links_navigation_and_journeys():
    d = doc()
    target = d.journeys[0].steps[1]
    out = ds.apply_operations(d, [{"op": "remove_screen", "id": target}]).document
    assert target not in {c.target for s in out.screens for c in s.components}
    assert target not in {i.screen for i in out.navigation.items}
    assert out.journeys and all(target not in j.steps for j in out.journeys)
    assert "broken_link" not in codes(out)


def test_checks_name_real_problems():
    d = doc()
    d.screens[0].components[2].target = "ghost"
    d.screens.append(ds.Screen(id="lonely", name="Lonely"))
    d.screens[1].components.append(ds.Component(id="x1", type="input"))
    found = codes(d)
    assert {"broken_link", "unreachable", "empty_screen", "unlabelled"} <= found


def test_journey_gap_is_reported():
    d = doc()
    d.navigation = ds.Navigation(kind="none")
    d.journeys.append(
        ds.Journey(
            id="j",
            name="Odd",
            steps=[d.screens[1].id, d.screens[0].id][::-1] + [d.screens[2].id],
        )
    )
    assert "journey_gap" in codes(d)


def test_starter_uses_the_briefs_own_wording_instead_of_filler():
    d = ds.starter(
        ds.Brief(
            name="Study Planner",
            features=["Plan a week"],
            summary="Plan study sessions around exams.",
            sample_entries=["Algebra revision, 45 min", "Essay outline, 30 min"],
        )
    )
    texts = [c.text for s in d.screens for c in s.components]
    assert "Plan study sessions around exams." in texts
    lists = [c for s in d.screens for c in s.components if c.type == "list"]
    assert lists[0].items == ["Algebra revision, 45 min", "Essay outline, 30 min"]
    assert "Describe what this app does" not in " ".join(texts)


def test_starter_plans_requirements_and_a_default_architecture():
    d = doc()
    assert [r.title for r in d.requirements] == ["Browse menu", "Track order"]
    assert all(r.screens for r in d.requirements)
    assert [v.kind for v in d.services] == ["app", "api", "database"]
    assert "unplaced" not in "".join(codes(d))


def test_data_model_and_services_are_edited_with_checked_operations():
    d = doc()
    out = ds.apply_operations(
        d,
        [
            {"op": "add_entity", "name": "Customer", "fields": ["email: text"]},
            {
                "op": "add_entity",
                "name": "Order",
                "fields": ["total: number"],
                "links": [{"to": "entity-1", "kind": "has_one"}],
            },
            {"op": "add_service", "name": "Payments", "kind": "external", "uses": []},
            {
                "op": "set_stack",
                "layer": "Frontend",
                "choice": "Vue",
                "why": "team skill",
            },
            {"op": "add_entity", "name": "Bad", "links": [{"to": "entity-99"}]},
        ],
    )
    d = out.document
    assert [e.name for e in d.entities] == ["Customer", "Order"]
    assert [c.choice for c in d.stack if c.layer == "Frontend"] == ["Vue"]
    assert out.refused and "already exist" in out.refused[0]["reason"]


def test_removing_an_item_removes_what_pointed_at_it_and_checks_find_gaps():
    d = ds.apply_operations(
        doc(),
        [
            {"op": "add_entity", "name": "Customer", "fields": ["email: text"]},
            {"op": "add_requirement", "title": "Reorder", "screens": []},
            {"op": "remove_plan_item", "kind": "service", "id": "service-3"},
        ],
    ).document
    assert all("service-3" not in v.uses for v in d.services)
    assert {"requirement_unplaced", "no_database"} <= codes(d)


def test_the_build_plan_counts_the_data_model_and_services_as_assumptions():
    d = doc()
    before = ds.build_plan(d)["total_hours"]
    d = ds.apply_operations(
        d, [{"op": "add_entity", "name": "Customer", "fields": ["a: text"]}]
    ).document
    plan = ds.build_plan(d)
    assert plan["total_hours"] > before
    assert any(
        m["title"] == "Build the data model and services" for m in plan["milestones"]
    )


def test_starter_draws_each_feature_by_what_a_person_does_there():
    d = ds.starter(
        ds.Brief(
            name="CareQueue",
            kind="booking",
            features=["Book an appointment", "Track the queue", "Weekly reports",
                      "Get reminders by SMS"],
            records=[
                ds.Record(name="Appointment", fields=["patient name", "phone number",
                                                      "date", "time"]),
                ds.Record(name="Doctor", fields=["name", "speciality"]),
            ],
        )
    )  # fmt: skip
    assert not ds.check(d), [i.message for i in ds.check(d)]
    by_name = {s.name: [c.type for c in s.components] for s in d.screens}
    assert by_name["Book an appointment"].count("input") == 4
    assert "list" in by_name["Track the queue"]
    assert "table" in by_name["Weekly reports"]
    booked = next(j for j in d.journeys if j.name == "Book an appointment")
    assert booked.steps[-1] == next(s.id for s in d.screens if s.name == "Confirmation")
    fields = d.entities[1].fields
    assert "phone number: text" in fields and "date: date" in fields
    assert "Message sender" in [v.name for v in d.services]


def test_lists_and_forms_must_say_what_happens_when_empty_or_failed():
    d = doc()
    for screen in d.screens:
        screen.components = [c for c in screen.components if not c.state]
    assert {"no_empty_state", "no_error_state"} <= codes(d)


def _clinic():
    act = lambda label, to="": {"label": label, "goes_to": to}  # noqa: E731
    return ds.Brief(
        name="CareQueue",
        features=["Join the queue", "Call the next patient", "Export tax forms"],
        records=[{"name": "Visit", "fields": ["patient name", "token"]}],
        screens=[
            {
                "name": "Your place in line",
                "role": "Patient",
                "shows": "status",
                "facts": ["Your place: 4th", "Expected wait: about 25 min"],
                "actions": [act("Join the queue", "Join the queue")],
            },
            {
                "name": "Join the queue",
                "role": "Patient",
                "shows": "form",
                "fields": ["Phone", "Doctor: Dr Rao, Dr Iyer", "Note"],
                "actions": [act("Join", "Your place in line")],
                "when_done": "You are in line. We will text you when 2 people are ahead.",
            },
            {
                "name": "Today's queue",
                "role": "Receptionist",
                "shows": "list",
                "entries": ["Token 17, Meena R., with Dr Rao", "Token 18, Arun K."],
                "actions": [act("Call the next patient", "Visit record")],
            },
            {
                "name": "Visit record",
                "role": "Receptionist",
                "shows": "record",
                "facts": ["Token: 17", "Reason: fever"],
            },
            {
                "name": "Add a walk-in",
                "role": "Receptionist",
                "shows": "form",
                "fields": ["Patient name", "Phone"],
            },
        ],
    )


def test_each_role_gets_its_own_screens_menu_and_way_through():
    d = ds.starter(_clinic())
    by = {s.name: s for s in d.screens}
    problems = {(i.code, i.message) for i in ds.check(d)}
    # The one feature no screen covers is reported, not quietly dropped.
    assert problems == {
        ("requirement_unplaced", "No screen delivers 'Export tax forms'.")
    }
    assert by["Join the queue"].id in ds.menu(d, by["Your place in line"])
    assert by["Today's queue"].id not in ds.menu(d, by["Your place in line"])
    assert ds.reachable(d) == {s.id for s in d.screens}
    assert by["Receptionist sign in"].id in ds.links(by["Welcome"])
    doctor = next(c for c in by["Join the queue"].components if c.text == "Doctor")
    assert doctor.items == ["Dr Rao", "Dr Iyer"] and doctor.required
    place = next(c for c in by["Your place in line"].components if c.type == "stat")
    assert (place.text, place.items) == ("Your place", ["4th"])


def test_every_form_confirms_what_happened_and_leads_on():
    d = ds.starter(_clinic())
    names = {s.id: s.name for s in d.screens}
    walks = {j.name: [names[i] for i in j.steps] for j in d.journeys}
    assert walks["Patient: Join the queue"] == [
        "Your place in line",
        "Join the queue",
        "Join the queue done",
        "Your place in line",
    ]
    assert walks["Receptionist: open visit record"] == ["Today's queue", "Visit record"]
    done = next(s for s in d.screens if s.name == "Join the queue done")
    assert done.components[0].text == "You are in line"
    assert "text you" in done.components[1].text


def test_a_bare_screen_is_asked_for_once_more():
    import asyncio
    import json

    from app.services import design_modes

    full = _clinic().model_dump()
    thin = json.loads(json.dumps(full))
    for screen in thin["screens"]:
        screen.update(facts=[], entries=[], rows=[])

    class Model:
        asked = []

        async def complete_json(self, messages, schema):
            self.asked.append(messages)
            return json.dumps(thin if len(self.asked) == 1 else full)

    model = Model()
    brief = asyncio.run(
        design_modes.brief_from_text(design_modes.SOFTWARE, model, "A clinic queue", "")
    )
    assert len(model.asked) == 2
    assert "needs facts" in model.asked[1][-1]["content"]
    assert brief.model_dump() == full


def _clinic_app():
    pages = [("Home", "patient"), ("Queue", "staff"), ("Staff sign in", "")]
    screens = [
        ds.Screen(id=f"s{n}", name=name, route=f"/{n}", role=role)
        for n, (name, role) in enumerate(pages)
    ]
    screens[2].components = [
        ds.Component(id="c1", type="input", text="Password"),
        ds.Component(id="c2", type="button", text="Sign in", target="s1"),
    ]
    return ds.SoftwareDoc(
        name="CareQueue",
        screens=screens,
        entities=[
            ds.Entity(id="e1", name="Patient", fields=["Name: text"]),
            ds.Entity(id="e2", name="Appointment", fields=["Patient name: text"]),
        ],
    )


def test_a_clinic_app_says_what_protects_its_records():
    app = _clinic_app()

    def states(about="A queue app for small clinics"):
        return {n["name"]: n["state"] for n in ds.needs(app, about)}

    wanted = [
        "Sign-in for every kind of user",  # patients are not asked who they are
        "Each organisation's records kept apart",
        "Permissions for each role",
        "Records that point to each other",
        "A log of who opened which record",
    ]
    assert [states()[n] for n in wanted] == ["missing"] * 5

    app.screens[2].components.append(
        ds.Component(id="c3", type="card", text="Patient", target="s0")
    )
    app.entities[1].fields = ["Date: date"]
    app.entities[0].links = [ds.EntityLink(to="e2")]
    app.entities += [
        ds.Entity(id="e3", name="Clinic", links=[ds.EntityLink(to="e1")]),
        ds.Entity(id="e4", name="Staff member", fields=["Role: text"]),
        ds.Entity(id="e5", name="Access log", fields=["Who: text"]),
    ]
    assert [states()[n] for n in wanted] == ["modelled"] * 5
    # Drawing it does not review it.
    for review in ("Privacy and consent", "Security", "Backup and recovery"):
        assert states()[review] == "to_test"


def test_an_app_for_one_shop_is_not_asked_to_separate_clinics():
    names = {n["name"] for n in ds.needs(_clinic_app(), "A queue app for my clinic")}
    assert "Each organisation's records kept apart" not in names
    assert ds.needs(ds.SoftwareDoc(name="Notes")) == []


@pytest.mark.parametrize(
    "text, platform",
    [
        ("A web tool for warehouse managers", "web"),
        ("Accountants use it on their laptops", "web"),
        ("A mobile app for joggers", "mobile"),
        ("Farmers open it on their phones", "mobile"),
        ("A responsive booking tool", "both"),
        ("A desktop tool with an Android app for drivers", "both"),
        ("A shop that repairs phones and takes bookings by phone", "keep"),
    ],
)
def test_an_app_is_for_the_screens_the_person_named(text, platform):
    for guess in ("web", "mobile", "both"):
        brief = ds.keep_stated_platform(ds.Brief(platform=guess), text)
        assert brief.platform == (guess if platform == "keep" else platform)
