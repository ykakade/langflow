"""Run the installed Langflow application in a Windows WebView2 window."""

import os
import socket
import sys
import traceback
from pathlib import Path
from threading import Event, Thread

import uvicorn

PORT = 7868


def bind_listener(port: int) -> socket.socket:
    listener = socket.socket()
    try:
        if sys.platform == "win32":
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        listener.bind(("127.0.0.1", port))
    except OSError:
        listener.close()
        raise
    return listener


class DesktopServer(uvicorn.Server):
    def __init__(self, app, window, listener: socket.socket) -> None:
        host, port = listener.getsockname()
        super().__init__(uvicorn.Config(app, host=host, port=port, proxy_headers=False, lifespan="on"))
        self.window = window
        self.url = f"http://{host}:{port}"

    async def startup(self, sockets: list[socket.socket] | None = None) -> None:
        await super().startup(sockets)
        if self.started and not self.should_exit:
            self.window.load_url(self.url)


def create_app():
    from langflow.main import setup_app
    from langflow.services.deps import get_settings_service

    get_settings_service().settings.runtime_port = PORT
    return setup_app()


def desktop_password() -> str:
    import win32cred

    # Generic credentials are scoped to the signed-in Windows user. Windows
    # returns the saved credential without showing the dialog on later runs.
    _, password, _ = win32cred.CredUIPromptForCredentials(
        TargetName="LangflowDesktop",
        UserName="langflow",
        Flags=win32cred.CREDUI_FLAGS_GENERIC_CREDENTIALS
        | win32cred.CREDUI_FLAGS_KEEP_USERNAME
        | win32cred.CREDUI_FLAGS_PERSIST,
        UiInfo={
            "CaptionText": "Langflow Desktop",
            "MessageText": "Choose a local langflow password. Windows will save it in Credential Manager.",
        },
    )
    return password


def run(data: Path) -> None:
    import webview

    os.environ.update(
        LANGFLOW_AUTO_LOGIN="false",
        LANGFLOW_SUPERUSER="langflow",
        LANGFLOW_CONFIG_DIR=str(data),
        LANGFLOW_DATABASE_URL=f"sqlite:///{(data / 'langflow.db').as_posix()}",
        LANGFLOW_HOST="127.0.0.1",
        LANGFLOW_PORT=str(PORT),
    )
    with bind_listener(PORT) as listener:
        # Langflow imports its CLI during lifespan shutdown. Its signal handlers
        # must be registered on the main thread, before starting the worker.
        os.environ["LANGFLOW_SUPERUSER_PASSWORD"] = desktop_password()
        try:
            import langflow.__main__  # noqa: F401
            from langflow.services.deps import get_settings_service

            get_settings_service()
        finally:
            del os.environ["LANGFLOW_SUPERUSER_PASSWORD"]

        window = webview.create_window("Langflow", html="<p>Starting Langflow…</p>", width=1200, height=800)
        if window is None:
            msg = "Could not create the WebView2 window"
            raise RuntimeError(msg)
        server = DesktopServer(create_app, window, listener)
        server.config.factory = True

        def serve() -> None:
            try:
                server.run(sockets=[listener])
            except (Exception, SystemExit):  # noqa: BLE001 - report startup failures in the window
                traceback.print_exc()
            if not server.started and not closed.is_set():
                window.load_html("<p>Langflow could not start. Check %LOCALAPPDATA%\\Langflow\\desktop.log.</p>")

        closed = Event()
        worker = Thread(target=serve, daemon=True)
        try:
            webview.start(worker.start, gui="edgechromium", private_mode=False, storage_path=str(data / "webview"))
        finally:
            closed.set()
            server.should_exit = True
            if worker.ident is not None:
                worker.join(timeout=15)


if __name__ == "__main__":
    import ctypes

    directory = Path(os.environ["LOCALAPPDATA"]) / "Langflow"
    directory.mkdir(parents=True, exist_ok=True)
    os.chdir(directory)
    # pythonw has no console. Set both streams before loading Langflow's logging stack.
    sys.stdout = sys.stderr = (directory / "desktop.log").open("w", encoding="utf-8", buffering=1)
    try:
        run(directory)
    except Exception:  # noqa: BLE001 - pythonw has no terminal for uncaught errors
        traceback.print_exc()
        ctypes.windll.user32.MessageBoxW(
            0, f"Cannot start Langflow. Check port {PORT} and {directory / 'desktop.log'}.", "Langflow", 16
        )
        sys.exit(1)
