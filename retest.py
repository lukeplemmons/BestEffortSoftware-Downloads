from pathlib import Path
import os, subprocess, tempfile, zipfile
import workflows

APPS = {
    "BECodeFormatter": ("application.jar",),
    "BEDeveloperWorkspace": ("application.jar",),
    "BEUltimateFiler": ("application.jar", "00008.jar"),
}
original_test = workflows.test

def patched_test(name, app, temp):
    patch_path = Path(__file__).parent / f"{name}-fix.jar"
    patch_dir = temp / "replacement classes"
    patch_dir.mkdir()
    with zipfile.ZipFile(patch_path) as patch:
        for entry in patch.namelist():
            if entry.endswith(".class"):
                patch.extract(entry, patch_dir)
    for name_in_package in APPS[name]:
        workflows.command(["jar", "uf", app / "lib" / name_in_package, "-C", patch_dir, "."])
    original_test(name, app, temp)

if __name__ == "__main__":
    import sys
    workflows.test = patched_test
    if len(sys.argv) == 1:
        sys.argv.extend(APPS)
    workflows.main()
