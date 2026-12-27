"""Build a Windows x64 installer with NSIS 3 on Windows or Linux."""

import hashlib
import shutil
import subprocess
import tempfile
from io import BytesIO
from pathlib import Path
from urllib.request import urlopen
from zipfile import ZipFile

UV_URL = (
    "https://files.pythonhosted.org/packages/59/e9/646732e4df8bf1bae092fc6ec6ba7342e761765e21be7abc9407d55d7212/"
    "uv-0.13.13-py3-none-win_amd64.whl"
)
UV_SHA256 = "1ea07f3b99c765389a9373b132d221da89fe592571a10c561a7f0571c5a2292f"


def extract_uv(wheel: bytes, destination: Path) -> None:
    if hashlib.sha256(wheel).hexdigest() != UV_SHA256:
        msg = "Unexpected checksum for the Windows uv wheel"
        raise ValueError(msg)
    with ZipFile(BytesIO(wheel)) as archive:
        (destination / "uv.exe").write_bytes(archive.read("uv-0.13.13.data/scripts/uv.exe"))
        (destination / "uv-license.txt").write_bytes(archive.read("uv-0.13.13.dist-info/licenses/LICENSE-MIT"))


def build() -> None:
    compiler = shutil.which("makensis")
    if not compiler:
        msg = "Install NSIS 3 and add makensis to PATH"
        raise FileNotFoundError(msg)
    with tempfile.TemporaryDirectory() as directory:
        stage = Path(directory)
        with urlopen(UV_URL, timeout=60) as response:  # noqa: S310 - pinned HTTPS URL and checksum
            extract_uv(response.read(), stage)
        for name in ("launcher.py", "setup.nsi"):
            shutil.copyfile(Path(__file__).with_name(name), stage / name)
        subprocess.run([compiler, "setup.nsi"], cwd=stage, check=True)  # noqa: S603
        shutil.copyfile(stage / "LangflowSetup.exe", Path.cwd() / "LangflowSetup.exe")


if __name__ == "__main__":
    build()
