"""Build the macOS desktop app.

uv run --project backend python scripts/build_desktop.py [--version X] [--skip-package]
"""

import argparse
import os
import plistlib
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "build" / "desktop"


def run(*cmd: str, cwd: Path = ROOT, env: dict | None = None) -> None:
    subprocess.run(cmd, cwd=cwd, env=env, check=True)


def build_frontend(version: str) -> Path:
    """Static export from a copy without proxy.ts, which an export cannot run
    (backend/app/desktop/web.py does its job)."""
    shutil.rmtree(OUT, ignore_errors=True)
    frontend = OUT / "frontend"
    skip = shutil.ignore_patterns(
        "node_modules",
        ".next",
        "out",
        "tests",
        ".env*",
        "test-results",
        "playwright-report",
    )
    shutil.copytree(ROOT / "frontend", frontend, ignore=skip)
    shutil.copytree(ROOT / "assets", OUT / "assets")  # read by the prebuild script
    (frontend / "src" / "proxy.ts").unlink()
    env = {
        **os.environ,
        "DESKTOP_BUILD": "1",
        "NEXT_PUBLIC_DESKTOP": "1",
        "NEXT_PUBLIC_API_URL": "",  # same origin as the backend
        "NEXT_PUBLIC_APP_VERSION": version,
    }
    run("npm", "ci", cwd=frontend, env=env)
    run("npm", "run", "build", cwd=frontend, env=env)
    return frontend / "out"


def bundle(web: Path, version: str) -> None:
    (OUT / "version.txt").write_text(version)
    data = [
        (ROOT / "backend" / "alembic", "alembic"),
        (ROOT / "backend" / "app" / "assets", "app/assets"),
        (ROOT / "frontend" / "messages", "i18n"),
        (web, "web"),
        (OUT / "version.txt", "."),
    ]
    args = [a for src, dst in data for a in ("--add-data", f"{src}{os.pathsep}{dst}")]
    for name in ("app", "uvicorn", "keyring"):
        args += ["--collect-submodules", name]
    args += ["--collect-all", "apprise", "--collect-data", "tzdata"]
    args += ["--collect-data", "fpdf", "--copy-metadata", "keyring"]
    run(
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--windowed",
        "--name", "Olibilo",
        "--icon", str(ROOT / "assets" / "olibilo-icon-1024.png"),
        "--osx-bundle-identifier", "pl.olibilo.app",
        "--distpath", str(OUT / "dist"),
        "--workpath", str(OUT / "work"),
        "--specpath", str(OUT),
        *args,
        str(ROOT / "backend" / "desktop.py"),
    )  # fmt: skip


def stamp(version: str) -> None:
    """PyInstaller writes version 0.0.0 into Info.plist; "About Olibilo" reads it."""
    app = OUT / "dist" / "Olibilo.app"
    plist = app / "Contents" / "Info.plist"
    info = plistlib.loads(plist.read_bytes())
    info["CFBundleShortVersionString"] = info["CFBundleVersion"] = version
    info["LSMinimumSystemVersion"] = "14.0"  # numpy's binaries need it
    plist.write_bytes(plistlib.dumps(info))
    # the edit broke the ad-hoc signature, without which Apple Silicon won't run it
    run("codesign", "--force", "--deep", "--sign", "-", str(app))


def package(version: str) -> Path:
    stage = OUT / "dmg"
    stage.mkdir()
    # cp -R keeps the symlinks inside the bundle
    run("cp", "-R", str(OUT / "dist" / "Olibilo.app"), str(stage))
    (stage / "Applications").symlink_to("/Applications")
    dmg = OUT / f"Olibilo-{version}-macos-arm64.dmg"
    run(
        "hdiutil", "create", "-volname", "Olibilo", "-srcfolder", str(stage),
        "-ov", "-format", "UDZO", str(dmg),
    )  # fmt: skip
    return dmg


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", default="dev")
    parser.add_argument("--skip-package", action="store_true")
    options = parser.parse_args()
    bundle(build_frontend(options.version), options.version)
    stamp(options.version)
    if not options.skip_package:
        package(options.version)
