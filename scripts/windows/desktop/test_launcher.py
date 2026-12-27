# ruff: noqa: S101
import socket
from contextlib import asynccontextmanager, closing
from http.client import HTTPConnection
from threading import Event, Thread
from unittest.mock import Mock

import pytest
from launcher import DesktopServer, bind_listener
from starlette.applications import Starlette
from starlette.responses import PlainTextResponse
from starlette.routing import Route


def test_busy_port_does_not_attach_to_another_service():
    with bind_listener(0) as listener:
        host, port = listener.getsockname()
        assert host == "127.0.0.1"
        with pytest.raises(OSError, match=r".+"), bind_listener(port):
            pytest.fail("Two applications acquired the same desktop port")


def test_window_opens_after_startup_and_shutdown_releases_port():
    ready = Event()
    stopped = Event()

    async def index(_request):
        return PlainTextResponse("Langflow")

    @asynccontextmanager
    async def lifespan(_app):
        yield
        stopped.set()

    app = Starlette(routes=[Route("/", index)], lifespan=lifespan)
    window = Mock()
    window.load_url.side_effect = lambda _url: ready.set()
    with bind_listener(0) as listener:
        host, port = listener.getsockname()
        server = DesktopServer(app, window, listener)
        thread = Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        try:
            assert ready.wait(5)
            window.load_url.assert_called_once_with(f"http://{host}:{port}")
            with closing(HTTPConnection(host, port, timeout=3)) as connection:
                connection.request("GET", "/")
                assert connection.getresponse().read() == b"Langflow"
        finally:
            server.should_exit = True
            thread.join(5)
    assert stopped.is_set()
    assert not thread.is_alive()
    with socket.socket() as probe:
        assert probe.connect_ex((host, port)) != 0


def test_failed_startup_never_navigates():
    @asynccontextmanager
    async def lifespan(_app):
        msg = "database startup failed"
        raise RuntimeError(msg)
        yield

    window = Mock()
    with bind_listener(0) as listener:
        server = DesktopServer(Starlette(lifespan=lifespan), window, listener)
        with pytest.raises(SystemExit, match="3"):
            server.run(sockets=[listener])
    assert not server.started
    window.load_url.assert_not_called()


def test_rejects_changed_uv_before_extracting(tmp_path):
    from build_installer import extract_uv

    with pytest.raises(ValueError, match="checksum"):
        extract_uv(b"bad download", tmp_path)
    assert not list(tmp_path.iterdir())


def test_close_during_startup_skips_navigation():
    window = Mock()
    with bind_listener(0) as listener:
        server = DesktopServer(Starlette(), window, listener)
        server.should_exit = True
        server.run(sockets=[listener])
    window.load_url.assert_not_called()
