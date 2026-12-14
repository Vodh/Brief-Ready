from backend.shared.models.session import ProjectSession
from backend.shared.store.session_store import SessionStore


def s(sid: str) -> ProjectSession:
    return ProjectSession(session_id=sid, original_text="x", analysis_text="x")


def test_save_get_and_ttl() -> None:
    now = [0.0]
    store = SessionStore(ttl_minutes=1, clock=lambda: now[0])
    store.save(s("a"))
    assert store.get("a") is not None
    now[0] = 61
    assert store.get("a") is None


def test_max_sessions_evicts_least_recent() -> None:
    store = SessionStore(max_sessions=2)
    store.save(s("a"))
    store.save(s("b"))
    store.get("a")
    store.save(s("c"))
    assert store.get("b") is None and store.get("a") is not None and len(store) == 2


def test_update_saves_only_when_change_succeeds() -> None:
    store = SessionStore()
    s = ProjectSession(session_id="a", original_text="hi", analysis_text="hi")
    store.save(s)

    def bump(x: ProjectSession) -> tuple[ProjectSession, str]:
        return x.model_copy(update={"notices": ["changed"]}), "ok"

    def boom(x: ProjectSession) -> tuple[ProjectSession, str]:
        raise ValueError("refused")

    assert store.update("missing", bump) is None
    result = store.update("a", bump)
    assert result is not None and result[1] == "ok"
    try:
        store.update("a", boom)
    except ValueError:
        pass
    saved = store.get("a")
    assert saved is not None and saved.notices == ["changed"]
