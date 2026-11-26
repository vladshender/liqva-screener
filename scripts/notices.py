"""Collect installed Python/npm notices, without adding third-party code to the repo."""

import importlib.metadata
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "documents/07-Implementation/licenses"
OUT.mkdir(parents=True, exist_ok=True)
inventory: list[dict[str, object]] = []
for package in sorted(importlib.metadata.distributions(), key=lambda p: p.metadata["Name"].lower()):
    name = package.metadata["Name"]
    files: list[str] = []
    for item in package.files or []:
        if any(word in item.name.lower() for word in ("license", "notice", "copying")):
            if ".dist-info" not in str(item):
                continue
            dest = OUT / f"python-{name}-{item.name}.txt"
            dest.write_text(
                Path(package.locate_file(item)).read_text(encoding="utf-8"), encoding="utf-8"
            )
            files.append(dest.name)
    inventory.append(
        {
            "name": name,
            "version": package.version,
            "ecosystem": "python",
            "license": package.metadata.get("License-Expression")
            or package.metadata.get("License"),
            "files": files,
        }
    )
lock = json.loads((ROOT / "frontend/package-lock.json").read_text())
for path, package in lock["packages"].items():
    if not path:
        continue
    files = []
    directory = ROOT / "frontend" / path
    if directory.is_dir():
        for item in directory.iterdir():
            if item.is_file() and any(
                word in item.name.lower() for word in ("license", "notice", "copying")
            ):
                dest = OUT / f"npm-{path.replace('/', '_')}-{item.name}.txt"
                dest.write_text(item.read_text(encoding="utf-8"), encoding="utf-8")
                files.append(dest.name)
    inventory.append(
        {
            "name": path,
            "version": package["version"],
            "ecosystem": "npm",
            "license": package.get("license"),
            "files": files,
        }
    )
supplements = {
    "node_modules/lightweight-charts": ["upstream-lightweight-charts-5.3.0-NOTICE.txt"],
    "node_modules/fancy-canvas": ["upstream-fancy-canvas-2.1.0-LICENSE.txt"],
}
for package in inventory:
    for filename in supplements.get(str(package["name"]), []):
        if not (OUT / filename).is_file():
            raise FileNotFoundError(filename)
        files = package["files"]
        assert isinstance(files, list)
        files.append(filename)
(OUT.parent / "license-inventory.json").write_text(
    json.dumps(inventory, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
)
print(f"Collected notices: {len(inventory)} packages")
