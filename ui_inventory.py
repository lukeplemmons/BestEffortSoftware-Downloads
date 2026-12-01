from pathlib import Path
import hashlib
import os
import platform
import signal
import subprocess
import sys
import tempfile
import time
import zipfile

APPS = "BEAccounting BEAppDesigner BECatalog BEClassCommandDesigner BECoach BECodeFormatter BEDataExport BEDataImport BEDatabaseDesigner BEDeveloperWorkspace BEPublisher BEUltimateFiler BEVideoProject BEWargame BEWoodworkingDesigner".split()
R3 = {"BECodeFormatter", "BEDeveloperWorkspace", "BEUltimateFiler"}
URL = "https://github.com/lukeplemmons/BestEffortSoftware-Downloads/releases/download/v2026.11.30-portable-preview."
WIN = os.name == "nt"
CLASSIFIER = "win" if WIN else "mac-aarch64" if platform.machine() == "arm64" else "mac"

def download(revision, name, destination):
    subprocess.run(["curl", "-fsSL", "--retry", "3", "--max-time", "220",
                    f"{URL}{revision}/{name}", "-o", str(destination)], check=True)

def inventory(name, root, sums):
    revision = "3" if name in R3 else "2"
    basename = f"{name}-portable-2026-11-30"
    asset = f"{basename}-r{revision}.zip"
    archive = root / asset
    download(revision, asset, archive)
    with archive.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != sums[revision][asset]:
            raise RuntimeError("Release checksum mismatch")
    with zipfile.ZipFile(archive) as source:
        source.extractall(root)
    app = root / basename
    agent = root / "ui-probe.jar"
    classes = root / "probe classes"
    classes.mkdir()
    subprocess.run(["javac", "--module-path", str(app / "javafx" / CLASSIFIER),
                    "--add-modules", "javafx.controls", "-d", str(classes), "UiProbe.java"], check=True)
    manifest = root / "agent.txt"
    manifest.write_text("Premain-Class: UiProbe\n")
    subprocess.run(["jar", "cfm", str(agent), str(manifest), "-C", str(classes), "."], check=True)
    home = root / "Fresh Home"
    home.mkdir()
    marker = root / "controls.txt"
    launch = ["cmd.exe", "/d", "/c", "launch.cmd"] if WIN else ["bash", "launch.sh"]
    env = dict(os.environ, HOME=str(home), USERPROFILE=str(home), APPDATA=str(home/"roaming"),
               LOCALAPPDATA=str(home/"local"), BE_PORTABLE_DATA_HOME=str(home/"state"))
    env["JDK_JAVA_OPTIONS"] = f'"-Duser.home={home}" "-javaagent:{agent}={marker}"'
    if os.getenv("BE_RUN_UI_ACTIONS") == "1":
        env["JDK_JAVA_OPTIONS"] += f" -Dbe.test.app={name}"
    if os.getenv("BE_RUN_UI_FORMS") == "1":
        env["JDK_JAVA_OPTIONS"] += " -Dbe.test.form=true"
    log = root / "app.log"
    with log.open("w") as console:
        child = subprocess.Popen(launch, cwd=app, env=env, stdout=console,
                                 stderr=subprocess.STDOUT, start_new_session=not WIN)
        try:
            deadline = time.monotonic() + 60
            while time.monotonic() < deadline and child.poll() is None:
                if marker.exists() and marker.stat().st_size:
                    report = marker.read_text(encoding="utf-8").strip()
                    print(f"UI INVENTORY {name}\n{report}\nEND UI INVENTORY {name}", flush=True)
                    return
                time.sleep(.5)
            raise RuntimeError("Control evidence was not produced. " + log.read_text(encoding="utf-8", errors="replace")[-2400:])
        finally:
            if WIN:
                subprocess.run(["taskkill", "/pid", str(child.pid), "/t", "/f"], capture_output=True)
            else:
                try:
                    os.killpg(child.pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass
            try:
                child.wait(timeout=10)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait(timeout=10)

def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    failed = []
    with tempfile.TemporaryDirectory(prefix="BE Desktop UI ", ignore_cleanup_errors=True) as folder:
        root = Path(folder)
        sums = {}
        for revision in ("2", "3"):
            filename = f"PORTABLE-R{revision}-SHA256SUMS"
            download(revision, filename, root / filename)
            sums[revision] = {name: digest for digest, name in (
                line.split() for line in (root / filename).read_text().splitlines())}
        for name in (sys.argv[2:] or APPS[int(sys.argv[1])::3]):
            try:
                with tempfile.TemporaryDirectory(dir=root, ignore_cleanup_errors=True) as scratch:
                    inventory(name, Path(scratch), sums)
            except Exception as error:
                print("UI INVENTORY FAIL", name, error, flush=True)
                failed.append(name)
    if failed:
        raise SystemExit("Inventory failed: " + ", ".join(failed))

if __name__ == "__main__":
    main()
