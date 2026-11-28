"""Build and verify a Microsoft Store MSIX layout using confirmed Partner Center identity.

This module is intentionally separate from package_msix.py, which is QA-only.
It never invents a Store version and refuses QA identities or publishers.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

from PIL import Image, ImageDraw, ImageFont

PKG = "http://schemas.microsoft.com/appx/manifest/foundation/windows10"
UAP = "http://schemas.microsoft.com/appx/manifest/uap/windows10"
UAP10 = "http://schemas.microsoft.com/appx/manifest/uap/windows10/10"
RESCAP = "http://schemas.microsoft.com/appx/manifest/foundation/windows10/restrictedcapabilities"
for prefix, namespace in (("", PKG), ("uap", UAP), ("uap10", UAP10), ("rescap", RESCAP)):
    ET.register_namespace(prefix, namespace)

LOGO_SIZES = {
    "StoreLogo.png": (50, 50),
    "Square44x44Logo.png": (44, 44),
    "Square71x71Logo.png": (71, 71),
    "Square150x150Logo.png": (150, 150),
    "Square310x310Logo.png": (310, 310),
    "Wide310x150Logo.png": (310, 150),
}
VERSION_RE = re.compile(r"^(\d{1,5})\.(\d{1,5})\.(\d{1,5})\.(\d{1,5})$")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest().upper()


def load_config(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    required = {
        "product", "display_name", "description", "identity_name", "publisher",
        "publisher_display_name", "store_product_id", "pfn", "sid", "app_id",
        "exe_name", "qa_baseline_head", "store_version",
    }
    missing = sorted(required - data.keys())
    if missing:
        raise ValueError(f"Missing Store identity fields: {', '.join(missing)}")
    joined = json.dumps(data, ensure_ascii=False)
    if "QATEST." in joined or "QA-LOCAL-UNSIGNED-NOT-FOR-STORE" in joined:
        raise ValueError("QA-only identity markers are forbidden in Store configuration")
    return data


def validate_version(version: str) -> str:
    match = VERSION_RE.fullmatch(version)
    if not match:
        raise ValueError("Store version must be Major.Minor.Build.Revision")
    values = tuple(int(value) for value in match.groups())
    if values[0] == 0 or any(value > 65535 for value in values):
        raise ValueError("Store version components must be 0..65535 and Major must be non-zero")
    if values[3] != 0:
        raise ValueError("Revision must be 0; Microsoft Store reserves the fourth component")
    return version


def git_state(root: Path) -> dict:
    def run(*args: str) -> str:
        return subprocess.check_output(args, cwd=root, text=True, encoding="utf-8").strip()
    return {
        "head": run("git", "rev-parse", "HEAD"),
        "branch": run("git", "branch", "--show-current"),
        "dirty": bool(run("git", "status", "--porcelain")),
    }


def draw_logo(path: Path, size: tuple[int, int], accent: str, glyph: str) -> None:
    width, height = size
    scale = max(3, 768 // max(width, height))
    canvas = (width * scale, height * scale)
    image = Image.new("RGB", canvas, "#050A12")
    draw = ImageDraw.Draw(image)
    inset = int(min(canvas) * 0.075)
    draw.rounded_rectangle(
        (inset, inset, canvas[0] - inset, canvas[1] - inset),
        radius=max(6, int(min(canvas) * 0.18)), fill="#101E31", outline=accent,
        width=max(3, scale * 2),
    )
    cx, cy = canvas[0] // 2, canvas[1] // 2
    radius = int(min(canvas) * 0.24)
    draw.ellipse((cx - radius, cy - radius, cx + radius, cy + radius),
                 outline=accent, width=max(4, scale * 3))
    for ratio in (0.48, 0.67, 0.84):
        rr = int(radius * ratio)
        draw.arc((cx - rr, cy - rr, cx + rr, cy + rr), 205, 335,
                 fill=accent, width=max(2, scale * 2))
    try:
        font = ImageFont.truetype("C:/Windows/Fonts/consolab.ttf",
                                  max(10, int(min(canvas) * 0.25)))
    except OSError:
        font = ImageFont.load_default()
    draw.text((cx, cy), glyph, fill="#F2F8FF", font=font, anchor="mm")
    path.parent.mkdir(parents=True, exist_ok=True)
    image.resize(size, Image.Resampling.LANCZOS).save(path)


def generate_assets(config: dict, output: Path) -> None:
    output.mkdir(parents=True, exist_ok=True)
    for name, size in LOGO_SIZES.items():
        draw_logo(output / name, size, config["accent"], config["glyph"])
    icon_images = []
    for edge in (16, 24, 32, 48, 64, 128, 256):
        temp = output / f".icon-{edge}.png"
        draw_logo(temp, (edge, edge), config["accent"], config["glyph"])
        with Image.open(temp) as opened:
            icon_images.append(opened.copy())
        temp.unlink()
    icon_images[-1].save(output / "AppIcon.ico", format="ICO", append_images=icon_images[:-1],
                         sizes=[image.size for image in icon_images])


def write_manifest(config: dict, version: str, layout: Path) -> None:
    root = ET.Element(f"{{{PKG}}}Package", {"IgnorableNamespaces": "uap uap10 rescap"})
    ET.SubElement(root, f"{{{PKG}}}Identity", {
        "Name": config["identity_name"], "Publisher": config["publisher"],
        "Version": version, "ProcessorArchitecture": "x64",
    })
    properties = ET.SubElement(root, f"{{{PKG}}}Properties")
    ET.SubElement(properties, f"{{{PKG}}}DisplayName").text = config["display_name"]
    ET.SubElement(properties, f"{{{PKG}}}PublisherDisplayName").text = config["publisher_display_name"]
    ET.SubElement(properties, f"{{{PKG}}}Description").text = config["description"]
    ET.SubElement(properties, f"{{{PKG}}}Logo").text = "Assets/StoreLogo.png"
    resources = ET.SubElement(root, f"{{{PKG}}}Resources")
    for language in ("en-us", "ja-jp"):
        ET.SubElement(resources, f"{{{PKG}}}Resource", {"Language": language})
    dependencies = ET.SubElement(root, f"{{{PKG}}}Dependencies")
    ET.SubElement(dependencies, f"{{{PKG}}}TargetDeviceFamily", {
        "Name": "Windows.Desktop", "MinVersion": "10.0.19041.0",
        "MaxVersionTested": "10.0.26100.0",
    })
    applications = ET.SubElement(root, f"{{{PKG}}}Applications")
    application = ET.SubElement(applications, f"{{{PKG}}}Application", {
        "Id": config["app_id"], "Executable": config["exe_name"],
        f"{{{UAP10}}}RuntimeBehavior": "packagedClassicApp",
        f"{{{UAP10}}}TrustLevel": "mediumIL",
    })
    ET.SubElement(application, f"{{{UAP}}}VisualElements", {
        "DisplayName": config["display_name"], "Description": config["description"],
        "Square150x150Logo": "Assets/Square150x150Logo.png",
        "Square44x44Logo": "Assets/Square44x44Logo.png",
        "BackgroundColor": "#050A12",
    })
    capabilities = ET.SubElement(root, f"{{{PKG}}}Capabilities")
    ET.SubElement(capabilities, f"{{{RESCAP}}}Capability", {"Name": "runFullTrust"})
    ET.ElementTree(root).write(layout / "AppxManifest.xml", encoding="utf-8", xml_declaration=True)


def stage(config_path: Path, version: str, exe: Path, layout: Path, provenance: Path) -> None:
    config = load_config(config_path)
    validate_version(version)
    if config["store_version"] in {"UNKNOWN", "UNKNOWN_HOLD", "HOLD"}:
        raise ValueError("Store Version is UNKNOWN/HOLD. Record an approved value in store_identity.json first.")
    if config["store_version"] != version:
        raise ValueError("CLI version must exactly match the approved Store version in store_identity.json")
    if not exe.is_file() or exe.stat().st_size < 1_000_000:
        raise ValueError("Expected a compiled x64 Windows EXE")
    if layout.exists() and any(layout.iterdir()):
        raise ValueError("Layout must be empty; stale package content is forbidden")
    layout.mkdir(parents=True, exist_ok=True)
    generate_assets(config, layout / "Assets")
    embedded = layout / config["exe_name"]
    shutil.copyfile(exe, embedded)
    write_manifest(config, version, layout)
    root = config_path.resolve().parents[1]
    shutil.copyfile(root / "THIRD_PARTY_NOTICES.md", layout / "THIRD_PARTY_NOTICES.md")
    shutil.copyfile(root / "store" / "PRIVACY.md", layout / "PRIVACY.md")
    state = git_state(root)
    metadata = {
        "purpose": "MICROSOFT_STORE_UPLOAD_CANDIDATE",
        "product": config["product"], "repository": config["repository"],
        "branch": state["branch"], "source_head": state["head"], "source_dirty": state["dirty"],
        "qa_baseline_head": config["qa_baseline_head"], "identity": config["identity_name"],
        "publisher": config["publisher"], "publisher_display_name": config["publisher_display_name"],
        "store_product_id": config["store_product_id"], "pfn": config["pfn"], "sid": config["sid"],
        "version": version, "architecture": "x64", "embedded_exe": config["exe_name"],
        "source_exe_sha256": sha256(exe), "embedded_exe_sha256": sha256(embedded),
        "signature_method": "Microsoft Store re-signing after certification",
        "signature_status": "UNSIGNED_STORE_UPLOAD_CANDIDATE",
    }
    if metadata["source_exe_sha256"] != metadata["embedded_exe_sha256"]:
        raise RuntimeError("Embedded EXE hash mismatch")
    provenance.parent.mkdir(parents=True, exist_ok=True)
    provenance.write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(metadata, ensure_ascii=False, indent=2))


def verify(config_path: Path, version: str, source_exe: Path, unpacked: Path,
           package: Path, report: Path) -> None:
    config = load_config(config_path)
    validate_version(version)
    manifest = unpacked / "AppxManifest.xml"
    tree = ET.parse(manifest)
    identity = tree.find(f".//{{{PKG}}}Identity")
    assert identity is not None
    expected = {
        "Name": config["identity_name"], "Publisher": config["publisher"],
        "Version": version, "ProcessorArchitecture": "x64",
    }
    for key, value in expected.items():
        if identity.attrib.get(key) != value:
            raise RuntimeError(f"Manifest {key} mismatch")
    embedded = unpacked / config["exe_name"]
    if sha256(source_exe) != sha256(embedded):
        raise RuntimeError("Round-trip embedded EXE hash mismatch")
    for path in unpacked.rglob("*"):
        if path.is_file() and path.suffix.lower() in {".xml", ".json", ".md", ".txt"}:
            content = path.read_text(encoding="utf-8", errors="ignore")
            if "QATEST." in content or "QA-LOCAL-UNSIGNED-NOT-FOR-STORE" in content:
                raise RuntimeError(f"QA-only marker leaked into package: {path.name}")
    with zipfile.ZipFile(package) as archive:
        signed = "AppxSignature.p7x" in archive.namelist()
    result = {
        "status": "PASS", "package": package.name, "package_sha256": sha256(package),
        "identity": expected, "embedded_exe": config["exe_name"],
        "embedded_exe_sha256": sha256(embedded), "source_exe_sha256": sha256(source_exe),
        "signature_status": "SIGNED" if signed else "UNSIGNED_STORE_UPLOAD_CANDIDATE",
        "store_signature_expected": "Microsoft Store re-signs after certification",
    }
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    assets = sub.add_parser("assets")
    assets.add_argument("--config", type=Path, required=True)
    assets.add_argument("--out", type=Path, required=True)
    staging = sub.add_parser("stage")
    for target in (staging,):
        target.add_argument("--config", type=Path, required=True)
        target.add_argument("--version", required=True)
    staging.add_argument("--exe", type=Path, required=True)
    staging.add_argument("--layout", type=Path, required=True)
    staging.add_argument("--provenance", type=Path, required=True)
    checking = sub.add_parser("verify")
    checking.add_argument("--config", type=Path, required=True)
    checking.add_argument("--version", required=True)
    checking.add_argument("--source-exe", type=Path, required=True)
    checking.add_argument("--unpacked", type=Path, required=True)
    checking.add_argument("--package", type=Path, required=True)
    checking.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "assets":
        generate_assets(load_config(args.config), args.out)
    elif args.command == "stage":
        stage(args.config, args.version, args.exe, args.layout, args.provenance)
    else:
        verify(args.config, args.version, args.source_exe, args.unpacked, args.package, args.report)


if __name__ == "__main__":
    main()
