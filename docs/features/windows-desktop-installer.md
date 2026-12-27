# Build and test Langflow Desktop for Windows 11

The installer targets Windows 11 x64 with the Microsoft Edge WebView2 Runtime.
It needs network access during installation. It does not require administrator
rights, a separate Python installation, or a browser window.

## Build

Install Python 3.12 and NSIS 3.11 on the build host. Put
`makensis` on PATH. From the repository root, run:

```shell
python scripts/windows/desktop/build_installer.py
```

The builder checks the SHA-256 digest of the Windows uv wheel before it
extracts uv and its license. NSIS creates an unsigned `LangflowSetup.exe`
in the current directory. Sign the executable before distribution.

Setup installs a private Python 3.12 interpreter, Langflow 1.14.1 and
pywebview 6.2.1 with pywin32 312 under `%LOCALAPPDATA%\Programs\LangflowDesktop`.
It uses published packages. Local source edits are excluded. To update
the application, change `VERSION` in `setup.nsi` after the release reaches
PyPI and repeat the tests below. Transitive dependencies resolve at install time.

## Test the runtime

In a clean Python 3.12 environment, install the application and test dependencies.
Run this PowerShell example:

```powershell
python -m pip install langflow==1.14.1 pywebview==6.2.1 pywin32==312 pytest
$env:LANGFLOW_DESKTOP_TEST = "1"
python -m pytest -q scripts/windows/desktop
```

The integration test replaces the Windows credential dialog and native window. It starts the published
application with a temporary database, checks the editor and the chat and
database services, and waits for shutdown.

## Check the installer on Windows

1. Use a clean Windows 11 x64 user profile. Run `LangflowSetup.exe`.
   Choose a password for the local `langflow` account when Windows prompts
   you. Sign in and verify that the editor opens in a desktop window.
   For unattended installation, run `LangflowSetup.exe /S`, then open Langflow from Start.
2. Create a flow and close the window. Check that the server stops. Open
   Langflow from Start and check that the flow is still there.
3. Start a second instance. Check that it reports the port conflict and
   leaves the first instance running. The server binds only to `127.0.0.1:7868`.
4. Close Langflow and remove Langflow Desktop from Installed apps.
   Check that the shortcut and runtime are gone. Reinstall and verify that
   the flow is still available.

Setup leaves the database, configuration, WebView2 profile and startup log
in `%LOCALAPPDATA%\Langflow`. Back up this directory before deleting it.
Windows Credential Manager stores the `LangflowDesktop` credential separately.
Remove that credential when you remove the data permanently.

If startup fails, check `%LOCALAPPDATA%\Langflow\desktop.log`. If installation
fails, check the installer details and retry after restoring network access.
