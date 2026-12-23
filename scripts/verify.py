#!/usr/bin/env python3
"""Verify repo setup, Flatpak manifest, metainfo release notes, CI wiring, and GitHub Releases."""

import argparse
from datetime import date
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET

try:
    import tomllib
except ImportError:
    tomllib = None


MANIFEST_PATTERNS = (
    "flatpak/*.yaml",
    "flatpak/*.yml",
    "flatpak/*.json",
    "io.github.*.yaml",
    "io.github.*.yml",
    "io.github.*.json",
)
SECTIONS = ("all", "shared", "metainfo", "flatpak", "ci", "github")
KNOWN_FEATURES = {"shared", "rust", "flatpak", "metainfo", "ci", "github"}


def find_one(patterns):
    for pattern in patterns:
        matches = sorted(glob.glob(pattern))
        if matches:
            return matches
    return []


def read_cargo_meta():
    if not os.path.isfile("Cargo.toml"):
        return {}
    text = open("Cargo.toml", "r", encoding="utf-8").read()
    m_pkg = re.search(r"(?ms)^\[package\]\s*(.*?)(?=^\[|\Z)", text)
    block = m_pkg.group(1) if m_pkg else text
    meta = {}
    for key in ("name", "version", "license"):
        m = re.search(rf'^{key}\s*=\s*"([^"]+)"', block, re.MULTILINE)
        if m:
            meta[key] = m.group(1)
    return meta


def read_cargo_lock_version(pkg_name):
    if not pkg_name or not os.path.isfile("Cargo.lock"):
        return None
    text = open("Cargo.lock", "r", encoding="utf-8").read()
    for block in text.split("[[package]]")[1:]:
        m_name = re.search(r'^name\s*=\s*"([^"]+)"', block, re.MULTILINE)
        if m_name and m_name.group(1) == pkg_name:
            m_ver = re.search(r'^version\s*=\s*"([^"]+)"', block, re.MULTILINE)
            return m_ver.group(1) if m_ver else None
    return None


def read_manifest_meta(manifest_path):
    raw = open(manifest_path, "r", encoding="utf-8").read()
    meta = {"app_id": None, "runtime_version": None, "raw": raw}
    if manifest_path.endswith(".json"):
        try:
            data = json.loads(raw)
            meta["app_id"] = data.get("id") or data.get("app-id")
            rv = data.get("runtime-version")
            meta["runtime_version"] = str(rv) if rv is not None else None
        except json.JSONDecodeError:
            pass
    else:
        m_id = re.search(r"^(?:app-id|id):\s*['\"]?([^'\"\s#]+)['\"]?", raw, re.MULTILINE)
        if m_id:
            meta["app_id"] = m_id.group(1)
        m_rv = re.search(r"^runtime-version:\s*['\"]?([^'\"\s#]+)['\"]?", raw, re.MULTILINE)
        if m_rv:
            meta["runtime_version"] = m_rv.group(1)
    return meta


def load_shared_config():
    """Load optional .shared.toml. Returns (features_set_or_None, error_str_or_None)."""
    if not os.path.isfile(".shared.toml"):
        return None, None
    raw = open(".shared.toml", "rb").read()
    if tomllib is not None:
        try:
            data = tomllib.loads(raw.decode("utf-8"))
        except Exception as e:
            return None, f"Failed to parse .shared.toml: {e}"
        feats = data.get("features")
    else:
        m = re.search(r"(?ms)^features\s*=\s*\[(.*?)\]", raw.decode("utf-8"))
        feats = re.findall(r'["\']([^"\']+)["\']', m.group(1)) if m else None
    if feats is None:
        return None, None
    if not isinstance(feats, list) or not all(isinstance(x, str) for x in feats):
        return None, ".shared.toml 'features' must be a list of strings"
    unknown = sorted(set(feats) - KNOWN_FEATURES)
    if unknown:
        return None, f"Unknown feature(s) in .shared.toml: {', '.join(unknown)}"
    return set(feats), None


def load_metainfo_context():
    """Silently gather metainfo path, root, id, repo_url, and releases for cross-checks."""
    metainfos = find_one(("flatpak/*.metainfo.xml", "data/*.metainfo.xml"))
    ctx = {"matches": metainfos, "path": None, "root": None, "id": None, "repo_url": "", "releases": [], "parse_error": None}
    if len(metainfos) != 1:
        return ctx
    ctx["path"] = metainfos[0]
    try:
        root = ET.parse(metainfos[0]).getroot()
        ctx["root"] = root
        id_el = root.find("./id")
        ctx["id"] = id_el.text.strip() if id_el is not None and id_el.text else None
        for url_type in ("vcs-browser", "homepage"):
            el = root.find(f"./url[@type='{url_type}']")
            if el is not None and el.text and "github.com/" in el.text:
                ctx["repo_url"] = el.text.strip().rstrip("/")
                break
        ctx["releases"] = root.findall("./releases/release")
    except ET.ParseError as e:
        ctx["parse_error"] = e
    return ctx


def load_manifest_context():
    manifests = find_one(MANIFEST_PATTERNS)
    if len(manifests) != 1:
        return {"matches": manifests, "path": None, "meta": None}
    return {"matches": manifests, "path": manifests[0], "meta": read_manifest_meta(manifests[0])}


def main():
    parser = argparse.ArgumentParser(description="Verify shared repo, metainfo, CI, and GitHub setup.")
    parser.add_argument("section", nargs="?", default="all", choices=SECTIONS, help="Which check group to run.")
    parser.add_argument("--strict", action="store_true", help="Treat warnings as errors (exit non-zero).")
    args = parser.parse_args()

    run_all = args.section == "all"
    errors = 0
    warnings = 0

    def ok(msg):
        print(f"  ✅ {msg}")

    def info(msg):
        print(f"  ℹ️  {msg}")

    def warn(msg):
        nonlocal warnings
        warnings += 1
        print(f"  ⚠️  {msg}")

    def fail(msg):
        nonlocal errors
        errors += 1
        print(f"  ❌ {msg}")

    cargo = read_cargo_meta()
    mi = load_metainfo_context()
    mf = load_manifest_context()
    configured_features, cfg_err = load_shared_config()

    if cfg_err:
        print(f"Verifying {os.path.basename(os.getcwd())} ({args.section})")
        fail(cfg_err)
        print(f"\nSummary: {errors} error(s), {warnings} warning(s)")
        sys.exit(1)

    if configured_features is not None:
        features = configured_features
        profile_label = f".shared.toml: {', '.join(sorted(features))}"
    else:
        features = set()
        if os.path.isdir("shared/just") or os.path.isfile("justfile"):
            features.add("shared")
        if cargo:
            features.add("rust")
        if mf["matches"]:
            features.add("flatpak")
        if mi["matches"]:
            features.add("metainfo")
        if glob.glob(".github/workflows/*.yml") or glob.glob(".github/workflows/*.yaml"):
            features.add("ci")
        features.add("github")
        profile_label = f"auto-detected: {', '.join(sorted(features))}"

    repo_name = os.path.basename(os.getcwd())
    print(f"Verifying {repo_name} ({args.section}) [{profile_label}]")

    explicit_profile = configured_features is not None

    # 1. Shared submodule & justfile
    if run_all or args.section == "shared":
        print("\n[Justfile & shared submodule]")
        if os.path.isdir("shared/just"):
            ok("shared/ submodule is present and initialized")
            try:
                head = subprocess.check_output(["git", "-C", "shared", "rev-parse", "HEAD"], text=True, stderr=subprocess.DEVNULL).strip()
                ref = subprocess.check_output(["git", "-C", "shared", "rev-parse", "origin/main"], text=True, stderr=subprocess.DEVNULL).strip()
                if head == ref:
                    ok(f"shared/ matches local origin/main ({head[:7]})")
                else:
                    behind = subprocess.check_output(
                        ["git", "-C", "shared", "rev-list", "--count", f"{head}..{ref}"],
                        text=True,
                        stderr=subprocess.DEVNULL,
                    ).strip()
                    if behind.isdigit() and int(behind) > 0:
                        warn(f"shared/ is {behind} commit(s) behind local origin/main (run: git submodule update --remote shared)")
                    else:
                        ok(f"shared/ is at {head[:7]}")
            except Exception:
                pass
        elif explicit_profile and "shared" in features:
            fail("shared/ submodule required by .shared.toml but not found")
        else:
            warn("shared/ submodule not found (or not initialized)")

        if os.path.isfile("justfile"):
            jf = open("justfile", "r", encoding="utf-8").read()
            if "flatpak" in features:
                if "shared/just/flatpak.just" in jf:
                    ok("justfile uses shared/just/flatpak.just")
                else:
                    warn("justfile does not reference shared/just/flatpak.just")
            if "shared/just/release.just" in jf:
                ok("justfile uses shared/just/release.just")
            else:
                warn("justfile does not reference shared/just/release.just")
        else:
            warn("No justfile found")

        if "rust" in features and cargo.get("version"):
            lock_ver = read_cargo_lock_version(cargo.get("name"))
            if lock_ver:
                if lock_ver == cargo["version"]:
                    ok(f"Cargo.lock matches Cargo.toml ({cargo['version']})")
                else:
                    fail(f"Cargo.lock ({lock_ver}) does not match Cargo.toml ({cargo['version']})")

    # 2. Metainfo XML
    if args.section == "metainfo" or (run_all and "metainfo" in features):
        print("\n[Metainfo & release notes]")
        if not mi["matches"]:
            if explicit_profile and "metainfo" in features or args.section == "metainfo":
                fail("No *.metainfo.xml found in flatpak/ or data/")
            else:
                info("No metainfo.xml found")
        elif len(mi["matches"]) > 1:
            fail(f"Multiple *.metainfo.xml files found: {mi['matches']}")
        else:
            metainfo = mi["path"]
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

            if mi["parse_error"]:
                fail(f"Failed to parse {metainfo}: {mi['parse_error']}")
            else:
                root = mi["root"]
                metainfo_id = mi["id"]
                ln_el = root.find("./launchable[@type='desktop-id']")
                if ln_el is not None and ln_el.text:
                    launchable_id = ln_el.text.strip()
                    expected_desktop = f"{metainfo_id}.desktop" if metainfo_id else None
                    if expected_desktop and launchable_id != expected_desktop:
                        fail(f"<launchable> ({launchable_id}) does not match <id> ({expected_desktop})")
                    else:
                        ok(f"Launchable matches <id> ({launchable_id})")
                    desktop_hits = []
                    skip_dirs = {"build-dir", "target", "build", "repo", ".git", ".flatpak-builder", "shared"}
                    for dirpath, dirnames, filenames in os.walk("."):
                        dirnames[:] = [d for d in dirnames if d not in skip_dirs]
                        if launchable_id in filenames:
                            desktop_hits.append(os.path.relpath(os.path.join(dirpath, launchable_id), "."))
                            break
                    if desktop_hits:
                        ok(f"Desktop file exists: {desktop_hits[0]}")
                    else:
                        warn(f"Desktop file {launchable_id} not found in repo")

                lic_el = root.find("./project_license")
                mi_license = lic_el.text.strip() if lic_el is not None and lic_el.text else None
                if cargo.get("license") and mi_license:
                    if cargo["license"] == mi_license:
                        ok(f"License matches Cargo.toml ({mi_license})")
                    else:
                        warn(f"License mismatch: Cargo.toml={cargo['license']} vs metainfo={mi_license}")

                releases = mi["releases"]
                if not releases:
                    fail("Metainfo has no <release> entries")
                else:
                    ok(f"Found {len(releases)} <release> entries")
                    cargo_ver = cargo.get("version")
                    latest_ver = releases[0].attrib.get("version", "")
                    if cargo_ver:
                        if latest_ver == cargo_ver:
                            ok(f"Latest release ({latest_ver}) matches Cargo.toml ({cargo_ver})")
                        else:
                            fail(f"Latest release ({latest_ver}) does not match Cargo.toml ({cargo_ver})")

                    seen_vers = set()
                    dup_vers = []
                    bad_dates = []
                    parsed_dates = []
                    missing_desc = []
                    todo_desc = []
                    missing_url = []

                    for rel in releases:
                        ver = rel.attrib.get("version", "?")
                        if ver in seen_vers:
                            dup_vers.append(ver)
                        seen_vers.add(ver)

                        d_str = rel.attrib.get("date", "")
                        try:
                            parsed_dates.append((ver, date.fromisoformat(d_str)))
                        except ValueError:
                            bad_dates.append(f"{ver} ({d_str or 'missing'})")

                        desc = rel.find("description")
                        if desc is None or len(desc) == 0:
                            missing_desc.append(ver)
                        elif "TODO" in "".join(desc.itertext()):
                            todo_desc.append(ver)
                        if rel.find("./url[@type='details']") is None:
                            missing_url.append(ver)

                    if dup_vers:
                        fail(f"Duplicate <release> versions: {', '.join(dup_vers)}")
                    else:
                        ok("No duplicate <release> versions")

                    if bad_dates:
                        fail(f"Invalid or missing release dates: {', '.join(bad_dates)}")
                    else:
                        out_of_order = [
                            f"{v1} ({d1}) before {v2} ({d2})"
                            for (v1, d1), (v2, d2) in zip(parsed_dates, parsed_dates[1:])
                            if d1 < d2
                        ]
                        if out_of_order:
                            warn(f"Release dates out of order: {'; '.join(out_of_order)}")
                        else:
                            ok("Release dates are valid and newest-first")

                    if todo_desc:
                        fail(f"Releases with TODO placeholders: {', '.join(todo_desc)}")
                    if missing_desc:
                        msg = f"Releases missing <description>: {', '.join(missing_desc)}"
                        (fail if latest_ver in missing_desc else warn)(msg)
                    else:
                        ok("All releases have <description> blocks")

                    if missing_url:
                        warn(f"Releases missing <url type=\"details\">: {', '.join(missing_url)}")
                    else:
                        ok("All releases have <url type=\"details\">")
    elif run_all:
        print("\n[Metainfo & release notes]")
        info("Not using metainfo (no *.metainfo.xml detected; add \"metainfo\" to .shared.toml to require it)")

    # 3. Flatpak manifest
    if args.section == "flatpak" or (run_all and "flatpak" in features):
        print("\n[Flatpak manifest]")
        if not mf["matches"]:
            if (explicit_profile and "flatpak" in features) or args.section == "flatpak":
                fail("No Flatpak manifest found")
            else:
                info("Not packaged as Flatpak")
        elif len(mf["matches"]) > 1:
            fail(f"Multiple Flatpak manifests found: {mf['matches']}")
        else:
            mf_meta = mf["meta"]
            mf_text = mf_meta["raw"]
            ok(f"Manifest: {mf['path']}")

            if mf_meta["app_id"] and mi["id"]:
                if mf_meta["app_id"] == mi["id"]:
                    ok(f"Manifest app-id matches metainfo <id> ({mi['id']})")
                else:
                    fail(f"Manifest app-id ({mf_meta['app_id']}) does not match metainfo <id> ({mi['id']})")

            if re.search(r"sed\s+.*<release\s+version=", mf_text):
                fail("Manifest rewrites <release version=...> with sed (overwrites old versions!)")
            else:
                ok("Manifest does not rewrite release versions with sed")

            if mi["path"]:
                mi_name = os.path.basename(mi["path"])
                if mi_name in mf_text:
                    ok(f"Manifest references {mi_name}")
                else:
                    warn(f"Manifest does not mention {mi_name} (may be installed via meson/build system)")

            missing_assets = []
            for m in re.finditer(r"\binstall\s+-Dm?\d+\s+([^\s\"']+)", mf_text):
                src = m.group(1)
                if src.startswith(("target/", "build/", "/")) or "$" in src:
                    continue
                if not glob.glob(src):
                    missing_assets.append(src)
            if missing_assets:
                fail(f"Manifest install commands reference missing file(s): {', '.join(missing_assets)}")
            elif "install -D" in mf_text:
                ok("Manifest install source files exist")
    elif run_all:
        print("\n[Flatpak manifest]")
        info("Not packaged as Flatpak (no manifest detected; add \"flatpak\" to .shared.toml to require it)")

    # 4. GitHub Actions workflows
    if args.section == "ci" or (run_all and "ci" in features):
        print("\n[GitHub Actions workflows]")
        wf_files = sorted(glob.glob(".github/workflows/*.yml") + glob.glob(".github/workflows/*.yaml"))
        if not wf_files:
            if explicit_profile and "ci" in features:
                fail("No workflows found in .github/workflows/ (required by .shared.toml)")
            else:
                warn("No workflows found in .github/workflows/")
        else:
            combined = {wf: open(wf, "r", encoding="utf-8").read() for wf in wf_files}
            if any("irelandqlan/shared/.github/workflows/ci.yml" in t for t in combined.values()):
                ok("Uses shared reusable ci.yml workflow")
            else:
                warn("Not yet using irelandqlan/shared/.github/workflows/ci.yml")

            if "flatpak" in features:
                release_caller = None
                for wf, text in combined.items():
                    if "irelandqlan/shared/.github/workflows/flatpak-release.yml" in text:
                        release_caller = wf
                        break
                if release_caller:
                    ok(f"Uses shared reusable flatpak-release.yml workflow ({release_caller})")
                    if mf["meta"] and mf["meta"].get("runtime_version"):
                        m_rv = re.search(r"runtime-version:\s*['\"]?([^'\"\s#]+)['\"]?", combined[release_caller])
                        ci_rv = m_rv.group(1) if m_rv else "50"
                        if ci_rv == mf["meta"]["runtime_version"]:
                            ok(f"CI runtime-version ({ci_rv}) matches manifest")
                        else:
                            fail(f"CI runtime-version ({ci_rv}) does not match manifest ({mf['meta']['runtime_version']})")
                else:
                    warn("Not yet using irelandqlan/shared/.github/workflows/flatpak-release.yml")

            tag_workflows = [
                wf for wf, text in combined.items()
                if re.search(r"tags:\s*(\[\s*['\"]v\*['\"]\s*\]|\n\s*-\s*['\"]v\*['\"])", text)
            ]
            if len(tag_workflows) > 1:
                warn(f"Multiple workflows trigger on v* tags: {', '.join(tag_workflows)}")
            elif len(tag_workflows) == 1:
                ok(f"Single v* tag release workflow ({tag_workflows[0]})")
    elif run_all:
        print("\n[GitHub Actions workflows]")
        info("No CI workflows configured (add \"ci\" to .shared.toml to require them)")

    # 5. GitHub Releases parity
    if args.section == "github" or (run_all and "github" in features):
        print("\n[GitHub Releases parity]")
        if not mi["path"]:
            info("Skipping metainfo↔GitHub parity (no metainfo.xml in this repo)")
        elif not shutil.which("gh"):
            warn("gh CLI not installed; skipping GitHub release check")
        else:
            slug = ""
            if "github.com/" in mi["repo_url"]:
                slug = mi["repo_url"].split("github.com/", 1)[1].strip("/")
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
                    mi_vers = {rel.attrib.get("version", "") for rel in mi["releases"]}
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
