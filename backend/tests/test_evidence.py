"""Evidence files: what is accepted, who can reach them, and that deleting really deletes."""

import io
import zipfile

import pytest
from app.core.config import settings
from app.models.evidence import VentureEvidence
from sqlalchemy import func, select
from test_support import TEST_PASSWORD, share, venture
from tests.test_planning_api import url

PDF = b"%PDF-1.7\n1 0 obj\n"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 20


def office(*names):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name in ("[Content_Types].xml", *names):
            archive.writestr(name, "<x/>")
    return buffer.getvalue()


def upload(client, sid, name="report.pdf", content=PDF):
    return client.post(
        url(sid, "evidence"), content=content, headers={"X-Filename": name}
    )


@pytest.fixture
def people(client, make_user_client):
    sid = venture(client)
    editor = make_user_client("editor@example.com", display_name="Edith")
    viewer = make_user_client("viewer@example.com", display_name="Vik")
    stranger = make_user_client("stranger@example.com")
    share(client, sid, "editor@example.com", "editor")
    share(client, sid, "viewer@example.com", "viewer")
    return sid, client, editor, viewer, stranger


def test_a_file_is_stored_described_and_returned_only_as_a_download(client):
    sid = venture(client)
    saved = upload(client, sid, "Bench%20test.pdf").json()
    assert (saved["filename"], saved["media_type"]) == (
        "Bench test.pdf",
        "application/pdf",
    )
    details = {
        "description": "First bench test",
        "source": "College lab",
        "dated": "2026-11-02",
        "record": "readiness",
        "record_ref": "4",
    }
    described = client.put(url(sid, f"evidence/{saved['id']}"), json=details).json()
    assert {k: described[k] for k in details} == details
    file = client.get(url(sid, f"evidence/{saved['id']}/file"))
    assert file.content == PDF
    assert file.headers["content-disposition"].startswith("attachment;")
    assert file.headers["x-content-type-options"] == "nosniff"
    assert "sandbox" in file.headers["content-security-policy"]
    exported = client.get(url(sid, "export")).json()["evidence"]
    assert (
        exported[0]["description"] == "First bench test"
        and "content" not in exported[0]
    )


@pytest.mark.parametrize(
    ("name", "content"),
    [
        ("page.html", b"<script>alert(1)</script>"),
        ("drawing.svg", b"<svg onload='alert(1)'/>"),
        ("report.pdf", b"MZ\x90\x00 an executable"),
        ("photo.png", PDF),  # contents and name disagree
        ("notes.txt", b"MZ\x00\x01"),
        ("archive.docx", office("something/else.xml")),
        ("broken.docx", b"PK\x03\x04 not really a zip"),
        ("noname", PDF),
    ],
)
def test_other_kinds_of_file_are_refused(client, name, content):
    sid = venture(client)
    assert upload(client, sid, name, content).status_code == 415
    assert client.get(url(sid, "evidence")).json()["items"] == []


@pytest.mark.parametrize(
    ("name", "content"),
    [
        ("a.png", PNG),
        ("a.jpg", b"\xff\xd8\xff\xe0 data"),
        ("a.webp", b"RIFF\x00\x00\x00\x00WEBPVP8 "),
        ("a.docx", office("word/document.xml")),
        ("a.xlsx", office("xl/workbook.xml")),
        ("a.csv", "name,₹\n".encode()),
    ],
)
def test_the_accepted_kinds(client, name, content):
    assert upload(client, venture(client), name, content).status_code == 201


def test_macros_empty_files_and_sizes_are_refused(client, monkeypatch):
    sid = venture(client)
    macro = office("word/document.xml", "word/vbaProject.bin")
    assert upload(client, sid, "a.docx", macro).status_code == 422
    assert upload(client, sid, content=b"").status_code == 422
    monkeypatch.setattr(settings, "evidence_max_bytes", 1000)
    assert upload(client, sid, content=PDF + b"x" * 1000).status_code == 413
    monkeypatch.setattr(settings, "evidence_max_venture_bytes", 1500)
    assert upload(client, sid, content=PDF + b"x" * 900).status_code == 201
    assert upload(client, sid, content=PDF + b"x" * 900).status_code == 413


def test_a_name_cannot_carry_a_path_or_break_the_header(client):
    sid = venture(client)
    name = "..%2F..%2Fetc%2Fpass%22%0D%0AX-Evil%3A%201.pdf"
    saved = upload(client, sid, name).json()
    assert saved["filename"] == "passX-Evil 1.pdf"
    file = client.get(url(sid, f"evidence/{saved['id']}/file"))
    assert "x-evil" not in file.headers


def test_access_follows_the_venture(people):
    sid, owner, editor, viewer, stranger = people
    mine = upload(owner, sid).json()["id"]
    theirs = upload(editor, sid).json()["id"]
    assert upload(viewer, sid).status_code == 403
    assert upload(stranger, sid).status_code == 404
    file = url(sid, f"evidence/{mine}/file")
    assert viewer.get(file).status_code == 200
    assert stranger.get(file).status_code == 404
    one = url(sid, f"evidence/{mine}")
    assert viewer.put(one, json={}).status_code == 403
    assert editor.delete(one).status_code == 403  # added by the owner
    assert viewer.delete(one).status_code == 403
    assert editor.delete(url(sid, f"evidence/{theirs}")).status_code == 204
    assert owner.delete(one).status_code == 204
    assert owner.get(file).status_code == 404


def test_an_id_from_another_venture_does_not_open_through_mine(people):
    sid, owner, _, _, stranger = people
    secret = upload(owner, sid).json()["id"]
    own = venture(stranger)
    assert stranger.get(url(own, f"evidence/{secret}/file")).status_code == 404
    assert stranger.put(url(own, f"evidence/{secret}"), json={}).status_code == 404
    assert stranger.delete(url(own, f"evidence/{secret}")).status_code == 404


def test_evidence_only_attaches_to_entries_that_exist(client):
    sid = venture(client)
    one = url(sid, f"evidence/{upload(client, sid).json()['id']}")
    task = {"document": {"tasks": [{"id": "t1", "title": "Pilot"}]}}
    client.put(url(sid, "execution"), json=task)
    for record, ref, expected in [
        ("readiness", "10", 422),
        ("readiness", "9", 200),
        ("execution", "nope", 422),
        ("execution", "t1", 200),
        ("finance", "t1", 422),
    ]:
        body = {"record": record, "record_ref": ref}
        assert client.put(one, json=body).status_code == expected, (record, ref)


def test_deleting_the_venture_or_account_deletes_the_files(client, db_session):
    def stored():
        return db_session.scalar(select(func.count()).select_from(VentureEvidence))

    first, second = venture(client), venture(client)
    upload(client, first)
    upload(client, second)
    assert stored() == 2
    client.delete(f"/api/v1/startups/{first}")
    assert stored() == 1
    client.post("/api/v1/auth/delete-account", json={"password": TEST_PASSWORD})
    assert stored() == 0


def test_uploads_are_rate_limited_per_account_and_the_window_expires(
    client, make_user_client, monkeypatch, db_session
):
    from datetime import timedelta

    from app.models.user import RateLimitEvent
    from app.services import rate_limit
    from app.services.auth_service import utcnow

    monkeypatch.setitem(rate_limit.RULES, "evidence", (2, 300))
    sid = venture(client)
    other_sid = venture(other := make_user_client("other@example.com"))
    codes = [upload(client, sid).status_code for _ in range(3)]
    assert codes == [201, 201, 429]
    assert upload(other, other_sid).status_code == 201  # another account is unaffected
    for event in db_session.scalars(select(RateLimitEvent)):
        event.created_at = utcnow() - timedelta(seconds=301)
    db_session.commit()
    assert upload(client, sid).status_code == 201
