"""Viewer HTTP regression: every :19770 path returned HTTP 500.

Since hotfix release live-61822419 the pokegent-live viewer served all-500 on
every path (/ , /health, /telemetry, ...). Root cause is a dependency-drift
incompatibility: FastAPI's native OpenTelemetry telemetry middleware calls
``opentelemetry._logs.get_logger("fastapi", <version>, <provider>, schema_url=...)``
with positional args, but opentelemetry-api >= 1.46 changed that signature to
keyword-only, so every request raised ``TypeError: get_logger() takes 1
positional argument but 3 ...`` before the route handler ran. The game logic is
unaffected (the viewer's native telemetry is unused here).

This RED test drives the viewer ASGI app through a real HTTP/1.1 scope and
asserts ``/health`` answers 200. It fails on the broken dependency combo and
passes once the app no longer runs the native telemetry middleware.
"""

import asyncio


def _request(app, path="/health"):
    """Run the ASGI app for one GET request; return (started, status_code).

    FastAPI's native telemetry middleware wraps the request before any route
    handler, so on the broken dependency combo ``app(scope, ...)`` raises the
    TypeError instead of returning a response. We drive the ASGI protocol
    directly (no httpx/TestClient dependency) so the exception surfaces.
    """

    async def run():
        described = {}  # ASGI lifespan "description"; not needed but harmless
        scope = {
            "type": "http",
            "asgi": {"version": "3.0", "spec_version": "2.3"},
            "http_version": "1.1",
            "method": "GET",
            "scheme": "http",
            "path": path,
            "raw_path": path.encode(),
            "query_string": b"",
            "headers": [(b"host", b"127.0.0.1:19770")],
            "client": ("127.0.0.1", 12345),
            "server": ("127.0.0.1", 19770),
            "root_path": "",
            "state": described,
        }

        async def receive():
            return {"type": "http.request", "body": b"", "more_body": False}

        started, status = False, None

        async def send(message):
            nonlocal started, status
            if message["type"] == "http.response.start":
                started, status = True, message["status"]

        await app(scope, receive, send)
        return started, status

    return asyncio.run(run())


def _viewer_app():
    from addons.config import AddonConfig
    from pokegent.dashboard.server import create_app
    from pokegent.dashboard.state import ViewerState

    viewer = ViewerState(run_id="synthetic", decider="agent", max_steps=1, realtime=False)
    return create_app(viewer, AddonConfig())


def test_viewer_disables_fastapi_native_telemetry():
    """The viewer never runs FastAPI's native OpenTelemetry middleware.

    FastAPI >= 0.165 enables it (tracing/metrics/logs) by default, and its
    ``_logs.get_logger("fastapi", <version>, <provider>, ...)`` positional call
    crashes with opentelemetry-api == 1.46.0 (the arguments there are
    keyword-only), turning every :19770 path into HTTP 500. The viewer has no
    OpenTelemetry sink, so the middleware is pure risk. Red-minutes-anywhere:
    this assertion fails on the unfixed builder and passes once the app is
    constructed with telemetry disabled, whatever opentelemetry version CI
    resolves.
    """
    app = _viewer_app()
    telemetry = app._telemetry  # FastAPI's own config dict, stable interface
    assert telemetry["tracing"] is False, "viewer must not run FastAPI tracing"
    assert telemetry["metrics"] is False, "viewer must not run FastAPI metrics"
    assert telemetry["logs"] is False, "viewer must not run FastAPI logging"


def test_viewer_health_returns_200_not_500():
    from addons.config import AddonConfig
    from pokegent.dashboard.server import create_app
    from pokegent.dashboard.state import ViewerState

    viewer = ViewerState(run_id="synthetic", decider="agent", max_steps=1, realtime=False)
    app = create_app(viewer, AddonConfig())

    started, status = _request(app, "/health")

    assert started is True, "viewer did not answer the request (native telem middleware raised)"
    assert status == 200, f"viewer /health returned HTTP {status}, expected 200"
