"""The assistant's design tools draft proposals; they never save a design themselves."""

import asyncio
import uuid

from app.assistant import orchestrator, tools
from app.models.user import User
from app.services import design, design_modes, documents
from sqlalchemy import select
from test_support import venture


def context(client, db_session, can_write=True):
    sid = uuid.UUID(venture(client))
    user = db_session.scalar(select(User))
    return sid, tools.ToolContext(
        db=db_session, startup_id=sid, user=user, can_write=can_write
    )


def run(ctx, tool, **arguments):
    return asyncio.run(tools.execute(ctx, tool, arguments))


def test_layout_tool_stores_a_proposal_and_saves_no_scene(client, db_session):
    sid, ctx = context(client, db_session)
    result = run(
        ctx,
        "design_layout",
        brief={"venue": "cafe", "width_m": 8, "depth_m": 6, "seats": 12},
    )
    assert result.status == "ok"
    assert "proposal only: nothing was saved" in result.output.summary
    assert design.current_scene(db_session, sid) is None
    assert design.pending_proposal(db_session, sid) is not None


def test_layout_tool_needs_a_size(client, db_session):
    _, ctx = context(client, db_session)
    result = run(ctx, "design_layout", brief={"venue": "cafe"})
    assert result.status == "error"
    assert "size of the space" in result.error


def test_edit_tool_refuses_without_a_saved_design(client, db_session):
    _, ctx = context(client, db_session)
    result = run(ctx, "edit_design", operations=[{"op": "remove_object", "id": "x"}])
    assert result.status == "error"
    assert "no saved design" in result.error


def test_viewers_cannot_draft_changes(client, db_session):
    _, ctx = context(client, db_session, can_write=False)
    result = run(
        ctx, "design_layout", brief={"venue": "cafe", "width_m": 8, "depth_m": 6}
    )
    assert result.status == "error"
    assert "permission" in result.error


def test_saved_design_reports_when_nothing_is_saved(client, db_session):
    _, ctx = context(client, db_session, can_write=False)
    result = run(ctx, "saved_design")
    assert result.status == "ok"
    assert "No design has been saved" in result.output.summary


def test_a_change_that_cannot_be_made_is_an_error_not_an_empty_proposal(
    client, db_session
):
    sid, ctx = context(client, db_session)
    run(ctx, "design_layout", brief={"venue": "cafe", "width_m": 8, "depth_m": 6})
    design.approve(db_session, sid, ctx.user, 0)
    result = run(
        ctx, "edit_design", operations=[{"op": "remove_object", "id": "nothing"}]
    )
    assert result.status == "error"
    assert "Nothing could be changed" in result.error
    assert design.pending_proposal(db_session, sid) is None


def test_a_position_the_model_made_up_for_a_new_object_is_ignored(client, db_session):
    sid, ctx = context(client, db_session)
    run(ctx, "design_layout", brief={"venue": "workshop", "width_m": 9, "depth_m": 7})
    design.approve(db_session, sid, ctx.user, 0)
    result = run(
        ctx,
        "edit_design",
        operations=[{"op": "add_object", "asset": "workbench", "x": 50, "z": 50}],
    )
    assert result.status == "ok"
    proposal = design.pending_proposal(db_session, sid)
    added = proposal["scene"]["objects"][-1]
    assert added["asset"] == "workbench" and added["x"] < 9 and added["z"] < 7


def test_product_tool_drafts_a_connected_proposal_and_refuses_what_it_cannot_draw(
    client, db_session
):
    from app.services import design_modes

    sid, ctx = context(client, db_session)
    base = dict(
        name="Desk lamp", stated_width=None, stated_depth=None, stated_height=None,
        question="", names_a_physical_object=True,
    )  # fmt: skip

    def part(name, shape, size, to=None, side="top", **more):
        return {
            "name": name, "shape": shape, "width": size[0], "depth": size[1],
            "height": size[2], "bottom_diameter": None, "axis": "upright",
            "material": "steel", "attached_to": to, "side": side,
            "placement": "center", "count": 1, "tilt_forward": 0, "tilt_sideways": 0,
            "joint": "screwed", **more,
        }  # fmt: skip

    ok = run(
        ctx,
        "design_product",
        parts=[
            part("base", "cylinder", (160, 160, 20)),
            part("stem", "cylinder", (15, 15, 300), to="base"),
        ],
        **base,
    )
    assert ok.status == "ok" and "proposal only" in ok.output.summary
    assert design_modes.pending(design_modes.PRODUCT, db_session, sid) is not None

    unclear = run(
        ctx,
        "design_product",
        parts=[],
        **{**base, "names_a_physical_object": False, "question": "What is it?"},
    )
    assert unclear.status == "error"


def test_software_tool_drafts_screens_and_a_viewer_cannot_use_it(client, db_session):
    _, ctx = context(client, db_session)
    ok = run(
        ctx,
        "design_software",
        name="Study Planner",
        kind="generic",
        platform="mobile",
        features=["Plan a week"],
        summary="Plan study sessions around exams.",
        sample_entries=["Algebra revision, 45 min"],
    )
    assert ok.status == "ok" and "proposal only" in ok.output.summary
    assert "Screens: Home" in ok.output.summary
    sid, unnamed = context(client, db_session)
    ok = run(
        unnamed,
        "design_software",
        name="design_software",
        kind="generic",
        platform="mobile",
        features=["Plan a week"],
        summary="Plan study sessions around exams.",
        sample_entries=[],
    )
    drafted = design_modes.pending(design_modes.SOFTWARE, db_session, sid)
    assert "design_software" not in drafted["document"]["name"]
    _, viewer = context(client, db_session, can_write=False)
    refused = run(viewer, "design_software", name="X", features=[])
    assert refused.status == "error"


def test_a_refused_product_draft_is_corrected_once_from_the_refusal(client, use_model):
    from app.assistant.llm import ModelEvent, ToolCall
    from test_support import FakeModel, conversation, say, text

    def brief(base_part, stem_attached_to):
        def part(name, size, to):
            return {
                "name": name, "shape": "cylinder", "width": size[0], "depth": size[1],
                "height": size[2], "bottom_diameter": None, "axis": "upright",
                "material": "steel", "attached_to": to, "side": "top",
                "placement": "center", "count": 1, "tilt_forward": 0,
                "tilt_sideways": 0, "joint": "screwed",
            }  # fmt: skip

        return {
            "names_a_physical_object": True, "name": "Desk lamp",
            "stated_width": None, "stated_depth": None, "stated_height": None,
            "question": "",
            "parts": [part("base", (160, 160, 20), base_part), part("stem", (15, 15, 300), stem_attached_to)],
        }  # fmt: skip

    sid = venture(client)
    cid = conversation(client, sid)
    use_model(
        FakeModel(
            extractions=[{"facts": [], "skipped": []}, brief(None, "base")],
            routes=[["design"]],
            rounds=[
                [
                    ModelEvent(
                        "tool_calls",
                        tool_calls=[ToolCall("design_product", brief(None, "ghost"))],
                    )
                ],
                [text("Drafted a lamp.")],
            ],
        )
    )
    events = say(client, cid, "Design a desk lamp.")
    results = [
        e["call"]
        for e in events
        if e["type"] == "tool" and e["call"]["name"] == "design_product"
    ]
    assert [r["status"] for r in results] == ["ok"]  # the refusal was corrected, once


def test_changing_a_saved_design_edits_it_instead_of_drawing_a_new_one():
    plan = orchestrator.make_plan(["design"], True)
    room = {"space": ["Workbench"]}
    everything = {**room, "product": ["Lid"], "software": ["Home"]}

    def tool(text, saved):
        kept = orchestrator.edit_saved_design(plan, text, saved)
        return [t for t in kept.tools if t.startswith(("design_", "edit_"))]

    assert tool("In my saved 3D design, add one more workbench.", room) == [
        "edit_design"
    ]
    assert tool("make the counter wider", room) == ["edit_design"]
    assert tool("Add a loyalty screen", everything) == ["edit_software"]
    assert tool("Make the lid taller", everything) == ["edit_product"]
    # With nothing saved, or a whole new design asked for, the drawing tools stay.
    for text, saved in (
        ("Add one more workbench", {}),
        ("Design a café for 20 people", room),
        ("Add a mobile app for ordering", room),
        ("Start over and place everything along the wall", room),
    ):
        assert "design_layout" in tool(text, saved), text


def test_the_reply_to_an_edit_says_what_the_design_code_did():
    done = {
        "status": "ok",
        "data": {"applied": ["Moved Counter."], "refused": [], "problems": 0},
    }
    reply = orchestrator.edit_reply(done)
    assert "- Moved Counter." in reply and "wider" not in reply
    failed = {"status": "error", "error": "Nothing could be changed: no free space"}
    assert "didn't change your design" in orchestrator.edit_reply(failed)
    assert "pydantic" not in orchestrator.edit_reply(
        {"status": "error", "error": "1 validation error (pydantic)"}
    )


def test_the_room_is_never_changed_because_no_app_is_saved():
    plan = orchestrator.edit_saved_design(
        orchestrator.make_plan(["design"], True),
        "Rename the app's first screen to Welcome",
        {"space": ["Counter"]},
    )
    assert orchestrator.editor_of(plan) == "edit_software"
    said = orchestrator.edit_reply(
        {"status": "error", "error": "There is no saved software design to change yet."}
    )
    assert "no saved software design" in said


def test_an_app_and_a_product_can_be_edited_from_chat(client, db_session):
    sid, ctx = context(client, db_session)
    brief = design_modes.SOFTWARE.brief_model(
        name="Rota", kind="generic", platform="mobile", features=["Plan a week"]
    )
    design_modes.propose_start(
        design_modes.SOFTWARE, db_session, sid, ctx.user, brief, "x"
    )
    design_modes.approve(design_modes.SOFTWARE, db_session, sid, ctx.user, 0)
    result = run(
        ctx, "edit_software", operations=[{"op": "add_screen", "name": "Loyalty"}]
    )
    assert result.status == "ok", result.error
    drafted = design_modes.pending(design_modes.SOFTWARE, db_session, sid)
    names = [s["name"] for s in drafted["document"]["screens"]]
    assert "Loyalty" in names and len(names) > 1
    assert "Rota" in run(ctx, "saved_design").output.summary


def test_funding_so_far_is_told_even_while_prices_are_missing(client, db_session):
    sid, ctx = context(client, db_session)
    option = {"kind": "new", "unit_price": 65000, "source": "quote"}
    items = [
        {"name": "Oven", "quantity": 1, "options": [option]},
        {"name": "Chair", "quantity": 12, "options": []},
    ]
    documents.save(
        db_session, sid, "procurement", {"items": items}, "Oven", ctx.user.id
    )
    said = run(ctx, "saved_plans").output.summary
    assert said.startswith("Money needed so far: ₹65,000")
    assert "real total is higher" in said


def test_first_tasks_go_into_an_empty_launch_plan(client, db_session):
    sid, ctx = context(client, db_session)
    mode = design_modes.EXECUTION
    add = [{"op": "add_item", "collection": "tasks", "item": {"title": "Sign lease"}}]
    proposal = design_modes.propose_operations(
        mode, db_session, sid, ctx.user, add, "x"
    )
    assert proposal["base_version"] == 0
    saved = design_modes.approve(mode, db_session, sid, ctx.user, 0)
    assert [t["title"] for t in saved["document"]["tasks"]] == ["Sign lease"]


def test_design_contents_are_counted_and_totalled_by_code():
    def row(asset, label, quantity, unit):
        total = None if unit is None else quantity * unit
        return {"asset": asset, "label": label, "quantity": quantity,
                "unit_cost": unit, "total": total}  # fmt: skip

    lines = [
        row("table_2", "Table for two", 5, 3500),
        row("table_round", "Round table", 1, 4500),
        row("oven", "Oven", 1, None),
    ]
    text = tools._contents({"lines": lines})
    assert "5 x Table for two (₹3,500 each, ₹17,500 in all)" in text
    assert "every table together: 6, ₹22,000" in text
    assert "1 x Oven (no price yet)" in text
