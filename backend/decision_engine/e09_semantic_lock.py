"""E09: Semantic Lock. A pure function of the requirement registry. No LLM.

- Must implement: Confirmed + approved, from evidence that may fill the brief (rule 4).
- Must not implement: rejected items.
- Must not decide without approval: everything else (Unclear, Missing, deferred, pending,
  review_needed, or caught in an open conflict). Nothing is guessed into the other lists.
- Business rules the client chose in a scenario (E06) are client decisions: Must implement.
"""

from collections.abc import Iterable

from backend.shared.models.enums import Flag, LockCategory, ReviewState, SourceType, Status
from backend.shared.models.requirement import RequirementRecord
from backend.shared.models.scenario import Scenario
from backend.shared.models.session import LockEntry, SemanticLock

BRIEF_SOURCES = frozenset({SourceType.CLIENT_QUOTE, SourceType.CLIENT_ANSWER, SourceType.USER_EDIT})


def _pending_reason(r: RequirementRecord) -> str:
    if Flag.CONFLICT in r.flags:
        return "Conflict: the request and an answer (or two parts of the request) disagree."
    if r.review_state is ReviewState.REVIEW_NEEDED:
        return "Needs review: evidence could not be verified."
    if r.review_state is ReviewState.DEFERRED:
        return "Deferred: still open."
    if r.status is Status.MISSING:
        return "Missing: the request does not settle this."
    if r.status is Status.UNCLEAR:
        return f"Unclear: {r.open_detail}" if r.open_detail else "Unclear wording."
    return "Stated in the request, not signed off yet."


def build_lock(
    requirements: Iterable[RequirementRecord], scenarios: Iterable[Scenario] = ()
) -> SemanticLock:
    lock = SemanticLock()
    for s in scenarios:
        chosen = next((r for r in s.responses if r.id == s.chosen_response_id), None)
        if chosen is not None:
            lock.must_implement.append(
                LockEntry(
                    item_id=s.id,
                    text=chosen.rule,
                    category=LockCategory.MUST_IMPLEMENT,
                    reason=f'Business rule the client chose for "{s.title}".',
                )
            )
    for r in requirements:
        if r.review_state is ReviewState.REJECTED:
            lock.must_not_implement.append(
                LockEntry(
                    item_id=r.id,
                    text=r.text,
                    category=LockCategory.MUST_NOT_IMPLEMENT,
                    reason="Rejected during review.",
                )
            )
        elif (
            r.status is Status.CONFIRMED
            and r.review_state is ReviewState.APPROVED
            and r.source_type in BRIEF_SOURCES
            and Flag.CONFLICT not in r.flags
        ):
            lock.must_implement.append(
                LockEntry(
                    item_id=r.id,
                    text=r.text,
                    category=LockCategory.MUST_IMPLEMENT,
                    reason="Confirmed and approved.",
                )
            )
        else:
            lock.must_not_decide_without_approval.append(
                LockEntry(
                    item_id=r.id,
                    text=r.text,
                    category=LockCategory.MUST_NOT_DECIDE_WITHOUT_APPROVAL,
                    reason=_pending_reason(r),
                )
            )
    return lock
