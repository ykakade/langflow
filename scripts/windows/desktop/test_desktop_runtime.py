"""Exercise the published application in a fresh process with only the GUI replaced."""

# ruff: noqa: S101
import json
import os
import secrets
import subprocess
import sys
from contextlib import closing
from http import HTTPStatus
from http.client import HTTPConnection
from pathlib import Path
from threading import Event
from unittest.mock import Mock, patch

import pytest


@pytest.mark.skipif(os.getenv("LANGFLOW_DESKTOP_TEST") != "1", reason="requires the desktop distribution")
def test_installed_app(tmp_path):
    result = subprocess.run(  # noqa: S603
        [sys.executable, str(Path(__file__).resolve())],
        cwd=tmp_path,
        env={**os.environ, "LANGFLOW_DO_NOT_TRACK": "true"},
        capture_output=True,
        timeout=240,
        check=False,
    )
    assert result.returncode == 0, result.stderr[-4000:]
    assert b"Application shutdown complete" in result.stderr
    assert (tmp_path / "langflow.db").stat().st_size > 0


def exercise_runtime():
    import launcher

    ready = Event()
    window = Mock()
    window.load_url.side_effect = lambda _url: ready.set()
    window.load_html.side_effect = lambda _html: ready.set()

    def start(start_worker, **options):
        assert options["gui"] == "edgechromium"
        assert "LANGFLOW_SUPERUSER_PASSWORD" not in os.environ
        assert os.environ["LANGFLOW_AUTO_LOGIN"] == "false"
        start_worker()
        assert ready.wait(180), window.mock_calls
        window.load_url.assert_called_once_with(f"http://127.0.0.1:{launcher.PORT}")
        with closing(HTTPConnection("127.0.0.1", launcher.PORT, timeout=10)) as connection:
            connection.request("GET", "/health_check")
            response = connection.getresponse()
            assert response.status == HTTPStatus.OK
            assert json.loads(response.read()) == {"status": "ok", "chat": "ok", "db": "ok"}
            connection.request("GET", "/")
            response = connection.getresponse()
            assert response.status == HTTPStatus.OK
            assert b"<html" in response.read()

    credentials = Mock()
    credentials.CREDUI_FLAGS_GENERIC_CREDENTIALS = 1
    credentials.CREDUI_FLAGS_KEEP_USERNAME = 2
    credentials.CREDUI_FLAGS_PERSIST = 4
    credentials.CredUIPromptForCredentials.return_value = ("langflow", secrets.token_urlsafe(32), True)
    with (
        launcher.bind_listener(0) as listener,
        patch.object(launcher, "PORT", listener.getsockname()[1]),
        patch.object(launcher, "bind_listener", return_value=listener),
        patch.dict(sys.modules, win32cred=credentials),
        patch("webview.create_window", return_value=window),
        patch("webview.start", start),
    ):
        launcher.run(Path.cwd())
        assert credentials.CredUIPromptForCredentials.call_args.kwargs["Flags"] == (1 | 2 | 4)


if __name__ == "__main__":
    exercise_runtime()
