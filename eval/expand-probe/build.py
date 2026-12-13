#!/usr/bin/env python3
"""Build an unsigned app-target RSS probe with a different main and bundle ID, outside the checkout."""
from pathlib import Path
import shutil
import subprocess

root = Path(__file__).resolve().parents[2]
run = Path.home() / "gw-ft/expand/app-probe"
run.mkdir(parents=True, exist_ok=True)
shutil.copytree(root / "Ghostwriter", run / "Ghostwriter", dirs_exist_ok=True, ignore=shutil.ignore_patterns("GhostwriterApp.swift"))
shutil.copyfile(Path(__file__).with_name("ExpansionProbe.swift"), run / "Ghostwriter/App/ExpansionProbe.swift")
if not (run / "Packages").exists():
    (run / "Packages").symlink_to(root / "Packages", target_is_directory=True)
project = (root / "project.yml").read_text().replace("com.mshl.ghostwriter", "com.gityeop.GhostwriterExpansionProbe")
project = project.replace("PRODUCT_NAME: Ghostwriter", "PRODUCT_NAME: GhostwriterExpansionProbe")
(run / "project.yml").write_text(project)
subprocess.run(["xcodegen", "generate"], cwd=run, check=True)
derived = run / "DerivedData"
subprocess.run(["xcodebuild", "-project", "Ghostwriter.xcodeproj", "-scheme", "Ghostwriter",
                "-configuration", "Release", "-destination", "platform=macOS,arch=arm64", "-jobs", "4",
                "-derivedDataPath", str(derived), "CODE_SIGNING_ALLOWED=NO", "CODE_SIGNING_REQUIRED=NO", "build"],
               cwd=run, check=True)
print(derived / "Build/Products/Release/GhostwriterExpansionProbe.app/Contents/MacOS/GhostwriterExpansionProbe")
