from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INTEGRATION_DIR = ROOT / "custom_components" / "config_editor"
REMOTE_ONLY_CHECKS = (
    "public GitHub repository",
    "HACS default repository PR",
)


@dataclass(frozen=True)
class Finding:
    status: str
    check: str
    detail: str


def _read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _ok(check: str, detail: str) -> Finding:
    return Finding("OK", check, detail)


def _fail(check: str, detail: str) -> Finding:
    return Finding("FAIL", check, detail)


def _remote(check: str, detail: str) -> Finding:
    return Finding("REMOTE", check, detail)


def _run(command: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, check=False, capture_output=True, text=True)


def _check_file(path: Path, check: str) -> Finding:
    if path.is_file():
        return _ok(check, str(path.relative_to(ROOT)))
    return _fail(check, f"missing {path.relative_to(ROOT)}")


def _check_required_manifest_keys(manifest: dict) -> list[Finding]:
    findings: list[Finding] = []
    required = ("domain", "documentation", "issue_tracker", "codeowners", "name", "version")
    for key in required:
        value = manifest.get(key)
        if value:
            findings.append(_ok(f"manifest {key}", repr(value)))
        else:
            findings.append(_fail(f"manifest {key}", "required by HACS integration publishing rules"))
    if manifest.get("domain") == "config_editor":
        findings.append(_ok("manifest domain matches folder", "config_editor"))
    else:
        findings.append(_fail("manifest domain matches folder", "expected 'config_editor'"))
    if manifest.get("config_flow") is True:
        findings.append(_ok("manifest config_flow", "true"))
    else:
        findings.append(_fail("manifest config_flow", "expected true"))
    if isinstance(manifest.get("requirements", []), list):
        findings.append(_ok("manifest requirements transparency", repr(manifest.get("requirements", []))))
    else:
        findings.append(_fail("manifest requirements transparency", "requirements must be a list"))
    return findings


def _check_single_integration() -> Finding:
    custom_components = ROOT / "custom_components"
    ignored = {"__pycache__"}
    integration_dirs = sorted(
        path.name for path in custom_components.iterdir() if path.is_dir() and not path.name.startswith(".")
    )
    managed_dirs = [name for name in integration_dirs if name not in ignored]
    if managed_dirs == ["config_editor"]:
        return _ok("single custom integration", "custom_components/config_editor")
    return _fail("single custom integration", f"found {managed_dirs!r}")


def _check_brand_icon() -> Finding:
    icon = INTEGRATION_DIR / "brand" / "icon.png"
    if not icon.is_file():
        return _fail("brand icon", "missing custom_components/config_editor/brand/icon.png")
    if icon.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"):
        return _ok("brand icon", "PNG icon exists")
    return _fail("brand icon", "icon.png is not a PNG file")


def _check_readme() -> list[Finding]:
    readme = ROOT / "README.md"
    if not readme.is_file():
        return [_fail("README", "missing README.md")]
    source = readme.read_text(encoding="utf-8")
    sections = (
        "HACS installation",
        "Manual installation",
        "Optional settings",
        "Restoring backups",
        "Security model",
        "Compatibility",
        "Validation",
        "Release packaging",
    )
    findings = [_ok("README exists", "README.md")]
    for section in sections:
        if f"## {section}" in source:
            findings.append(_ok(f"README section: {section}", "present"))
        else:
            findings.append(_fail(f"README section: {section}", "missing"))
    return findings


def _check_workflow(path: Path, required_text: tuple[str, ...], check: str) -> Finding:
    if not path.is_file():
        return _fail(check, f"missing {path.relative_to(ROOT)}")
    source = path.read_text(encoding="utf-8")
    missing = [text for text in required_text if text not in source]
    if missing:
        return _fail(check, f"missing {missing!r}")
    return _ok(check, str(path.relative_to(ROOT)))


def _check_version_consistency() -> list[Finding]:
    manifest = _read_json(INTEGRATION_DIR / "manifest.json")
    package = _read_json(ROOT / "package.json")
    package_lock = _read_json(ROOT / "package-lock.json")
    const_source = (INTEGRATION_DIR / "const.py").read_text(encoding="utf-8")
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")

    version = manifest.get("version")
    if not isinstance(version, str) or not version:
        return [_fail("release version consistency", "manifest version is missing")]

    errors: list[str] = []
    candidates = {
        "package.json": package.get("version"),
        "package-lock root": package_lock.get("version"),
        "package-lock package": package_lock.get("packages", {}).get("", {}).get("version"),
    }
    const_match = re.search(r'^PANEL_ASSET_VERSION = "([^"]+)"$', const_source, re.MULTILINE)
    candidates["const.py PANEL_ASSET_VERSION"] = const_match.group(1) if const_match else None
    for name, actual in candidates.items():
        if actual != version:
            errors.append(f"{name}: expected {version!r}, got {actual!r}")
    if not re.search(rf"^## {re.escape(version)}(?:\s+-|\s*$)", changelog, re.MULTILINE):
        errors.append(f"CHANGELOG.md: missing release heading for {version!r}")

    if errors:
        return [_fail("release version consistency", "; ".join(errors))]
    return [_ok("release version consistency", version)]


def _infer_repo_from_origin() -> str | None:
    result = _run(["git", "remote", "get-url", "origin"])
    if result.returncode != 0:
        return None
    remote = result.stdout.strip()
    if remote.endswith(".git"):
        remote = remote[:-4]
    match = re.search(r"github\.com[:/](?P<owner>[^/]+)/(?P<repo>[^/]+)$", remote)
    if not match:
        return None
    return f"{match.group('owner')}/{match.group('repo')}"


def _gh_json(args: list[str]) -> tuple[dict | list | None, str | None]:
    if shutil.which("gh") is None:
        return None, "GitHub CLI `gh` is not installed"
    result = _run(["gh", *args])
    if result.returncode != 0:
        stderr = result.stderr.strip() or result.stdout.strip()
        return None, stderr or "GitHub CLI command failed"
    try:
        return json.loads(result.stdout), None
    except json.JSONDecodeError as err:
        return None, f"GitHub CLI returned invalid JSON: {err}"


def _check_remote_repo(repo: str) -> list[Finding]:
    data, error = _gh_json(
        [
            "repo",
            "view",
            repo,
            "--json",
            "nameWithOwner,visibility,description,repositoryTopics,hasIssuesEnabled,isArchived",
        ]
    )
    if error is not None:
        return [_remote("GitHub private remote metadata", error)]
    if not isinstance(data, dict):
        return [_remote("GitHub private remote metadata", "unexpected GitHub CLI response")]

    findings: list[Finding] = []
    if data.get("nameWithOwner") == repo:
        findings.append(_ok("GitHub private remote accessible", repo))
    else:
        findings.append(
            _fail("GitHub private remote accessible", f"expected {repo!r}, got {data.get('nameWithOwner')!r}")
        )

    visibility = data.get("visibility")
    if visibility == "PUBLIC":
        findings.append(_ok("public GitHub repository", "repository is public"))
    else:
        findings.append(
            _remote("public GitHub repository", f"currently {visibility}; HACS default PR waits for public")
        )

    description = str(data.get("description") or "").strip()
    if description:
        findings.append(_ok("GitHub repository description", description))
    else:
        findings.append(_fail("GitHub repository description", "missing"))

    topics = data.get("repositoryTopics") or []
    topic_names = sorted(
        topic.get("name", "") for topic in topics if isinstance(topic, dict) and str(topic.get("name", "")).strip()
    )
    if topic_names:
        findings.append(_ok("GitHub repository topics", ", ".join(topic_names)))
    else:
        findings.append(_fail("GitHub repository topics", "missing"))

    if data.get("hasIssuesEnabled") is True:
        findings.append(_ok("GitHub Issues enabled", "true"))
    else:
        findings.append(_fail("GitHub Issues enabled", "false"))

    if data.get("isArchived") is False:
        findings.append(_ok("GitHub repository active", "not archived"))
    else:
        findings.append(_fail("GitHub repository active", "repository is archived"))

    findings.extend(_check_remote_release(repo))
    findings.extend(_check_remote_workflows(repo))
    return findings


def _check_remote_release(repo: str) -> list[Finding]:
    data, error = _gh_json(["release", "list", "--repo", repo, "--limit", "1", "--json", "tagName,name,isLatest"])
    if error is not None:
        return [_remote("full GitHub release page", error)]
    if isinstance(data, list) and data:
        latest = data[0]
        return [_ok("full GitHub release page", f"{latest.get('tagName')} {latest.get('name') or ''}".strip())]
    return [_fail("full GitHub release page", "no GitHub releases found")]


def _check_remote_workflows(repo: str) -> list[Finding]:
    data, error = _gh_json(
        [
            "run",
            "list",
            "--repo",
            repo,
            "--limit",
            "30",
            "--json",
            "workflowName,status,conclusion,headBranch,databaseId",
        ]
    )
    if error is not None:
        return [_remote("green GitHub workflow runs", error)]
    if not isinstance(data, list):
        return [_remote("green GitHub workflow runs", "unexpected GitHub CLI response")]

    findings: list[Finding] = []
    for workflow in ("Checks", "HACS", "Hassfest"):
        runs = [run for run in data if isinstance(run, dict) and run.get("workflowName") == workflow]
        successful = [run for run in runs if run.get("status") == "completed" and run.get("conclusion") == "success"]
        if successful:
            run = successful[0]
            findings.append(
                _ok(f"GitHub workflow {workflow}", f"run {run.get('databaseId')} on {run.get('headBranch')}")
            )
        else:
            findings.append(_fail(f"GitHub workflow {workflow}", "no successful recent run found"))
    return findings


def collect_findings(remote_repo: str | None = None) -> list[Finding]:
    findings: list[Finding] = [
        _check_file(ROOT / "hacs.json", "hacs.json"),
        _check_file(INTEGRATION_DIR / "manifest.json", "manifest.json"),
        _check_file(INTEGRATION_DIR / "__init__.py", "integration __init__.py"),
        _check_single_integration(),
        _check_brand_icon(),
    ]

    hacs = _read_json(ROOT / "hacs.json") if (ROOT / "hacs.json").is_file() else {}
    if hacs.get("name"):
        findings.append(_ok("hacs name", repr(hacs["name"])))
    else:
        findings.append(_fail("hacs name", "missing required display name"))
    if hacs.get("homeassistant"):
        findings.append(_ok("hacs minimum Home Assistant", repr(hacs["homeassistant"])))

    if (INTEGRATION_DIR / "manifest.json").is_file():
        findings.extend(_check_required_manifest_keys(_read_json(INTEGRATION_DIR / "manifest.json")))
        findings.extend(_check_version_consistency())

    findings.extend(_check_readme())
    findings.extend(
        [
            _check_workflow(
                ROOT / ".github" / "workflows" / "hacs.yml",
                ("hacs/action@", "category: integration"),
                "HACS workflow",
            ),
            _check_workflow(
                ROOT / ".github" / "workflows" / "hassfest.yml",
                ("home-assistant/actions/hassfest@",),
                "Hassfest workflow",
            ),
            _check_workflow(
                ROOT / ".github" / "workflows" / "checks.yml",
                ("python -m coverage run -m unittest discover -s tests", "npm run test:e2e"),
                "Checks workflow",
            ),
            _check_workflow(
                ROOT / ".github" / "workflows" / "release.yml",
                (
                    "workflow_dispatch",
                    "scripts/check_release_version.py",
                    "config-editor-panel-v${{ inputs.version }}.zip",
                ),
                "Release workflow",
            ),
        ]
    )
    if remote_repo is not None:
        findings.extend(_check_remote_repo(remote_repo))
    else:
        private_message = "not checked locally; pass --remote to inspect the private GitHub repository"
        findings.extend(_remote(check, private_message) for check in REMOTE_ONLY_CHECKS)
        findings.extend(
            _remote(check, private_message)
            for check in (
                "GitHub repository description",
                "GitHub repository topics",
                "GitHub Issues enabled",
                "full GitHub release page",
                "green GitHub workflow runs",
            )
        )
    return findings


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate local HACS default-readiness requirements.")
    parser.add_argument(
        "--require-remote",
        action="store_true",
        help="treat remote-only checks as failures; useful only after the repository is public",
    )
    parser.add_argument(
        "--remote",
        action="store_true",
        help="inspect the private GitHub remote with `gh`; this is read-only and does not make the repo public",
    )
    parser.add_argument("--repo", help="GitHub repository in owner/name form; defaults to origin when --remote is used")
    args = parser.parse_args()

    repo = args.repo
    if args.remote and repo is None:
        repo = _infer_repo_from_origin()
        if repo is None:
            print("Unable to infer GitHub repository from origin; pass --repo owner/name.")
            return 1

    findings = collect_findings(repo if args.remote else None)
    for finding in findings:
        print(f"{finding.status:6} {finding.check}: {finding.detail}")

    failed = [finding for finding in findings if finding.status == "FAIL"]
    if args.require_remote:
        failed.extend(finding for finding in findings if finding.status == "REMOTE")
    if failed:
        print(f"\n{len(failed)} HACS readiness check(s) failed.")
        return 1

    remote = sum(1 for finding in findings if finding.status == "REMOTE")
    print(f"\nLocal HACS readiness checks passed; {remote} remote-only check(s) still need public GitHub evidence.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
