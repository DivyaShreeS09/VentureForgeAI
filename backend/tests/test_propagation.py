"""One change after another: every place that shows a figure or a verdict follows."""

from test_support import venture
from tests.test_blueprint import save_finance
from tests.test_planning_api import url


def everywhere(client, sid):
    """What each workspace says now."""
    blueprint = client.get(url(sid, "blueprint")).json()["document"]
    return {
        "finance": client.get(url(sid, "finance")).json()["result"]["capital"]["total"],
        "blueprint": blueprint["figures"]["total"],
        "position": blueprint["position"],
        "overview": client.get(url(sid, "checkup")).json()["position"],
        "deck": str(blueprint["deck"]),
    }


def buy(client, sid, price, quantity=2, **option):
    item = {
        "name": "Loom",
        "quantity": quantity,
        "options": [{"kind": "new", "unit_price": price, "source": "quote", **option}],
    }
    body = {"items": [item], "horizon_months": 12}
    assert client.put(url(sid, "procurement"), json=body).status_code == 200
    return client.get(url(sid, "procurement")).json()["result"]["totals"]


def test_price_quantity_funds_tests_and_sources_reach_every_workspace(client):
    sid = venture(client)
    save_finance(client, sid)
    first = everywhere(client, sid)
    assert first["finance"] == first["blueprint"]

    totals = buy(client, sid, 20000, delivery=3000)
    assert (totals["goods"], totals["delivery"], totals["one_time"]) == (
        40000,
        3000,
        43000,
    )
    bought = everywhere(client, sid)
    assert bought["finance"] == bought["blueprint"] == first["finance"] + 43000
    assert bought["overview"] == bought["position"]

    buy(client, sid, 20000, quantity=1, delivery=3000)
    fewer = everywhere(client, sid)
    assert fewer["finance"] == fewer["blueprint"] == bought["finance"] - 20000

    save_finance(client, sid, opening_cash=5_000_000)
    funded = everywhere(client, sid)
    assert funded["position"]["money"]["status"] not in ("short", "unconfirmed")
    # Money in the bank says nothing about demand.
    assert funded["position"]["demand"] == fewer["position"]["demand"]

    trial = {
        "id": "e1",
        "hypothesis": "Weavers pay a deposit",
        "status": "finished",
        "tests": "payment",
        "learned": "against",
        "result": "0 of 14 paid",
        "ended_on": "2026-01-10",
    }
    plan = {"experiments": [trial]}
    assert client.put(url(sid, "execution"), json={"document": plan}).status_code == 200
    refused = everywhere(client, sid)
    assert refused["position"]["direction"] != funded["position"]["direction"]
    assert refused["overview"] == refused["position"]

    source = {
        "title": "Handloom demand is falling",
        "url": "https://example.org/a",
        "bears_on": "demand",
        "stance": "against",
    }
    kept = client.put(url(sid, "sources"), json={"items": [source]}).json()["items"][0]
    assert kept["kept_on"]
    open_questions = everywhere(client, sid)["overview"]["unresolved"]
    assert any("Handloom demand is falling" in u["text"] for u in open_questions)


def test_a_part_dropped_from_the_design_leaves_the_list_and_the_budget(client):
    sid = venture(client)
    save_finance(client, sid)

    def draw(*names):
        parts = [
            {"id": f"p{n}", "name": name, "unit_cost": 1000, "cost_source": "quote"}
            for n, name in enumerate(names)
        ]
        body = {"document": {"name": "Solar bench", "parts": parts}}
        assert client.put(url(sid, "design/product"), json=body).status_code == 200
        path = url(sid, "design/procurement")
        shown = client.get(path, params={"source": "product"}).json()
        done = client.post(
            f"{path}/apply",
            json={
                "procurement_version": shown["procurement_version"],
                "source": "product",
            },
        )
        assert done.status_code == 200
        return {c["item"]: c["action"] for c in shown["changes"]}

    before = everywhere(client, sid)["finance"]
    first = draw("Seat", "Pole")
    # What makes it work is asked for too, though the model has no shape for it.
    assert first["Battery"] == first["Charge controller"] == "add"
    assert everywhere(client, sid)["finance"] == before + 2000
    assert draw("Seat", "Roof")["Pole"] == "remove"
    after = everywhere(client, sid)
    assert after["finance"] == after["blueprint"] == before + 2000
    names = [
        i["name"]
        for i in client.get(url(sid, "procurement")).json()["document"]["items"]
    ]
    assert "Pole" not in names and "Roof" in names
