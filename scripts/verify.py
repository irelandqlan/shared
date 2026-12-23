#!/usr/bin/env python3
"""Verify repo setup, Flatpak manifest, metainfo release notes, and shared CI wiring."""

import argparse
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET


MANIFEST_PATTERNS = (
    "flatpak/*.yaml",
    "flatpak/*.yml",
    "flatpak/*.json",
    "io.github.*.yaml",
    "io.github.*.yml",
    "io.github.*.json",
)


def find_one(patterns):
    for pattern in patterns:
        matches = sorted(glob.glob(pattern))
        if matches:
            return matches
    return []


def read_cargo_version():
    if not os.path.isfile("Cargo.toml"):
        return None
    with open("Cargo.toml", "r", encoding="utf-8") as f:
        text = f.read()
    m = re.search(r'^version\s*=\s*"([^"]+)"', text, re.MULTILINE)
    return m.group(1) if m else None


def main():
    parser = argparse.ArgumentParser(description="Verify shared repo, metainfo, and CI setup.")
    parser.add_argument("--github", action="store_true", help="Also compare releases against GitHub via gh CLI.")
    parser.add_argument("--strict", action="store_true", help="Treat warnings as errors (exit non-zero).")
    args = parser.parse_args()

    errors = 0
    warnings = 0

    def ok(msg):
        print(f"  ✅ {msg}")

    def warn(msg):
        nonlocal warnings
        warnings += 1
        print(f"  ⚠️  {msg}")

    def fail(msg):
        nonlocal errors
        errors += 1
        print(f"  ❌ {msg}")

    repo_name = os.path.basename(os.getcwd())
    print(f"Verifying {repo_name} ({os.getcwd()})")

    # 1. Shared submodule & justfile
    print("\n[Justfile & shared submodule]")
    if os.path.isdir("shared/just"):
        ok("shared/ submodule is present and initialized")
    else:
        warn("shared/ submodule not found (or not initialized)")

    if os.path.isfile("justfile"):
        jf = open("justfile", "r", encoding="utf-8").read()
        for target in ("shared/just/flatpak.just", "shared/just/release.just"):
            if target in jf:
                ok(f"justfile uses {target}")
            else:
                warn(f"justfile does not reference {target}")
    else:
        warn("No justfile found")

    # 2. Metainfo XML
    print("\n[Metainfo & release notes]")
    metainfos = find_one(("flatpak/*.metainfo.xml", "data/*.metainfo.xml"))
    metainfo = metainfos[0] if len(metainfos) == 1 else None
    releases = []
    repo_url = ""

    if not metainfos:
        fail("No *.metainfo.xml found in flatpak/ or data/")
    elif len(metainfos) > 1:
        fail(f"Multiple *.metainfo.xml files found: {metainfos}")
    else:
        ok(f"Metainfo: {metainfo}")
        if shutil.which("appstreamcli"):
            res = subprocess.run(
                ["appstreamcli", "validate", "--no-net", metainfo],
                capture_output=True,
                text=True,
            )
            if res.returncode == 0:
                ok("appstreamcli validate --no-net passed")
            else:
                fail(f"appstreamcli validation failed:\n{res.stdout}{res.stderr}".strip())
        else:
            warn("appstreamcli not installed; skipping XML schema validation")

        try:
            root = ET.parse(metainfo).getroot()
            for url_type in ("vcs-browser", "homepage"):
                el = root.find(f"./url[@type='{url_type}']")
                if el is not None and el.text and "github.com/" in el.text:
                    repo_url = el.text.strip().rstrip("/")
                    break
            releases = root.findall("./releases/release")
            if not releases:
                fail("Metainfo has no <release> entries")
            else:
                ok(f"Found {len(releases)} <release> entries")
                cargo_ver = read_cargo_version()
                latest_ver = releases[0].attrib.get("version", "")
                if cargo_ver:
                    if latest_ver == cargo_ver:
                        ok(f"Latest release ({latest_ver}) matches Cargo.toml ({cargo_ver})")
                    else:
                        fail(f"Latest release ({latest_ver}) does not match Cargo.toml ({cargo_ver})")

                missing_desc = []
                todo_desc = []
                missing_url = []
                for rel in releases:
                    ver = rel.attrib.get("version", "?")
                    desc = rel.find("description")
                    if desc is None or len(desc) == 0:
                        missing_desc.append(ver)
                    elif "TODO" in "".join(desc.itertext()):
                        todo_desc.append(ver)
                    if rel.find("./url[@type='details']") is None:
                        missing_url.append(ver)

                if todo_desc:
                    fail(f"Releases with TODO placeholders: {', '.join(todo_desc)}")
                if missing_desc:
                    latest_missing = latest_ver in missing_desc
                    msg = f"Releases missing <description>: {', '.join(missing_desc)}"
                    (fail if latest_missing else warn)(msg)
                else:
                    ok("All releases have <description> blocks")

                if missing_url:
                    warn(f"Releases missing <url type=\"details\">: {', '.join(missing_url)}")
                else:
                    ok("All releases have <url type=\"details\">")
        except ET.ParseError as e:
            fail(f"Failed to parse {metainfo}: {e}")

    # 3. Flatpak manifest
    print("\n[Flatpak manifest]")
    manifests = find_one(MANIFEST_PATTERNS)
    if not manifests:
        warn("No Flatpak manifest found")
    elif len(manifests) > 1:
        fail(f"Multiple Flatpak manifests found: {manifests}")
    else:
        manifest = manifests[0]
        ok(f"Manifest: {manifest}")
        mf_text = open(manifest, "r", encoding="utf-8").read()
        if re.search(r"sed\s+.*<release\s+version=", mf_text):
            fail("Manifest rewrites <release version=...> with sed (overwrites old versions!)")
        else:
            ok("Manifest does not rewrite release versions with sed")
        if metainfo:
            mi_name = os.path.basename(metainfo)
            if mi_name in mf_text:
                ok(f"Manifest references {mi_name}")
            else:
                warn(f"Manifest does not mention {mi_name} (may be installed via meson/build system)")

    # 4. GitHub Actions workflows
    print("\n[GitHub Actions workflows]")
    wf_files = sorted(glob.glob(".github/workflows/*.yml") + glob.glob(".github/workflows/*.yaml"))
    if not wf_files:
        warn("No workflows found in .github/workflows/")
    else:
        combined = {wf: open(wf, "r", encoding="utf-8").read() for wf in wf_files}
        if any("irelandqlan/shared/.github/workflows/ci.yml" in t for t in combined.values()):
            ok("Uses shared reusable ci.yml workflow")
        else:
            warn("Not yet using irelandqlan/shared/.github/workflows/ci.yml")
        if any("irelandqlan/shared/.github/workflows/flatpak-release.yml" in t for t in combined.values()):
            ok("Uses shared reusable flatpak-release.yml workflow")
        else:
            warn("Not yet using irelandqlan/shared/.github/workflows/flatpak-release.yml")

    # 5. Optional GitHub Releases parity check
    if args.github:
        print("\n[GitHub Releases parity]")
        if not shutil.which("gh"):
            warn("gh CLI not installed; skipping GitHub release check")
        else:
            slug = ""
            if "github.com/" in repo_url:
                slug = repo_url.split("github.com/", 1)[1].strip("/")
            else:
                try:
                    remote = subprocess.check_output(["git", "remote", "get-url", "origin"], text=True).strip()
                    remote = re.sub(r"\.git$", "", remote)
                    if "github.com" in remote:
                        slug = remote.split("github.com", 1)[1].lstrip(":/")
                except Exception:
                    pass
            if not slug:
                warn("Could not determine GitHub owner/repo slug")
            else:
                res = subprocess.run(
                    ["gh", "api", f"repos/{slug}/releases?per_page=50"],
                    capture_output=True,
                    text=True,
                )
                if res.returncode != 0:
                    warn(f"gh api failed for {slug}: {res.stderr.strip()}")
                else:
                    gh_tags = {r["tag_name"].lstrip("v") for r in json.loads(res.stdout)}
                    mi_vers = {rel.attrib.get("version", "") for rel in releases}
                    only_gh = sorted(gh_tags - mi_vers, reverse=True)
                    only_mi = sorted(mi_vers - gh_tags, reverse=True)
                    if not only_gh and not only_mi:
                        ok(f"All {len(gh_tags)} GitHub releases match metainfo.xml")
                    else:
                        if only_gh:
                            warn(f"On GitHub but missing from metainfo.xml: {', '.join(only_gh)}")
                        if only_mi:
                            warn(f"In metainfo.xml but not published on GitHub: {', '.join(only_mi)}")

    print(f"\nSummary: {errors} error(s), {warnings} warning(s)")
    if errors > 0 or (args.strict and warnings > 0):
        sys.exit(1)


if __name__ == "__main__":
    main()
