"""The one session of a test process on the engine.

What: `shared_session`, `open_session` called once per process and the result reused by
every marked fixture; the geodatabase each test works in stays per test.

Why: `open_session` performs the process's first engine import and refuses when the
engine is already imported (ADR-0018 AR-D27), so two fixtures that each opened a session
would have the second refused. One memoised call keeps the rule as written. No test
writes the engine's environment, so a shared session reads back as applied in every test.
"""

from __future__ import annotations

import functools

from ag.adapters.arcpy.session import ArcpySession, open_session


@functools.cache
def shared_session() -> ArcpySession:
    """The process's session, opened on the first call."""
    return open_session()
