"""E10: the brief uses only validated registry data and says "To be confirmed" for gaps."""

from typing import Any

from backend.orchestration.e10_brief_generator import TBC, md_cell, render_brief, usable
from backend.shared.models.requirement import RequirementRecord
from backend.shared.models.session import ProjectSession

TEXT = "Build a menu page | with prices.\nNo login needed."


def rec(
    rid: str, quote: str | None, status: str = "confirmed", review: str = "pending", **kw: Any
) -> RequirementRecord:
    data: dict[str, Any] = {
        "id": rid,
        "text": f"text {rid}",
        "category": "deliverable",
        "status": status,
        "source_type": "client_quote" if quote else "ai_suggestion",
        "decision_area": "deliverables",
        "review_state": review,
    }
    if quote:
        start = TEXT.index(quote)
        data.update(quote=quote, span=(start, start + len(quote)))
    data.update(kw)
    return RequirementRecord(**data)


def session(*reqs: RequirementRecord, **kw: Any) -> ProjectSession:
    return ProjectSession(
        session_id="s", original_text=TEXT, analysis_text=TEXT, requirements=list(reqs), **kw
    )


def test_empty_registry_is_all_to_be_confirmed() -> None:
    md = render_brief(session()).markdown
    assert f"| Goal | {TBC} |" in md and f"| Timeline | {TBC} |" in md
    assert f"- [ ] {TBC}" in md


def test_original_request_is_shown_verbatim_as_blockquote() -> None:
    md = render_brief(session()).markdown
    assert "> Build a menu page | with prices.\n> No login needed." in md


def test_unconfirmed_items_never_reach_checklist_or_summary() -> None:
    s = session(
        rec("REQ-001", "menu page", status="unclear", review="approved"),
        rec("REQ-002", None, status="missing"),
    )
    brief = render_brief(s)
    assert brief.data["checklist"] == []
    assert brief.data["fields"]["Deliverables"] == TBC


def test_checklist_needs_confirmed_and_approved() -> None:
    s = session(rec("REQ-001", "menu page", review="approved"), rec("REQ-002", "No login needed"))
    assert render_brief(s).data["checklist"] == ["text REQ-001"]
    assert render_brief(s).data["fields"]["Deliverables"] == "text REQ-001; text REQ-002"


def test_rejected_items_are_excluded() -> None:
    s = session(rec("REQ-001", "menu page", review="rejected"))
    assert not usable(s.requirements[0])
    assert render_brief(s).data["lock"]["must_not_implement"][0]["item_id"] == "REQ-001"


def test_pipes_in_table_cells_are_escaped() -> None:
    assert md_cell("a | b\nc") == "a \\| b c"
    md = render_brief(session(rec("REQ-001", "menu page | with prices"))).markdown
    assert '"menu page \\| with prices"' in md


def test_saved_response_note_is_shown() -> None:
    md = render_brief(session(used_saved_responses=True)).markdown
    assert "saved demo responses" in md
