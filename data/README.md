# data/

Reserved for runtime data.

BriefReady currently keeps review sessions **in memory** (`backend/shared/store/session_store.py`):
each session lives for `SESSION_TTL_MINUTES` (default 120) and at most 200 sessions are kept, so a
server restart clears them. There is no database file, so this folder is empty apart from this
note. If persistent storage is added later, put its files here; `.gitignore` keeps everything in
this folder except this README out of git.

`backend/shared/paths.py` exposes this location as `DATA_DIR`.
