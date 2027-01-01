import copy
import json
import os
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
import yaml

PROPOSAL_PATH = Path("proposal.json")
GATE_LOG_PATH = Path("gate.log")
MANIFEST_PATH = Path("examples/bad/debug-test.yaml")
BASE_BRANCH = "main"


def run(cmd: list[str], capture: bool = False) -> str:
    result = subprocess.run(cmd, check=True, text=True, capture_output=capture)
    return result.stdout.strip() if capture else ""


def load_proposal() -> dict:
    if not PROPOSAL_PATH.exists():
        print("No proposal.json found. Exiting.", file=sys.stderr)
        sys.exit(1)
    with PROPOSAL_PATH.open("r", encoding="utf-8") as f:
        return json.load(f)


def append_gate_log(result: str, why: str, proposal: dict) -> None:
    entry = {
        "time": datetime.now(timezone.utc).isoformat(),
        "result": result,
        "why": why,
        "proposal": proposal,
    }
    with GATE_LOG_PATH.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")


def patch_manifest(proposal: dict) -> bool:
    if not MANIFEST_PATH.exists():
        raise FileNotFoundError(f"Manifest not found: {MANIFEST_PATH}")

    with MANIFEST_PATH.open("r", encoding="utf-8") as f:
        docs = list(yaml.safe_load_all(f))

    before = copy.deepcopy(docs)
    action = proposal.get("action")
    target_deployment = proposal.get("deployment")
    target_service = proposal.get("service")
    target_container = proposal.get("container")
    value = proposal.get("value")
    changed = False

    for doc in docs:
        if not isinstance(doc, dict):
            continue

        kind = doc.get("kind", "")
        meta = doc.get("metadata", {})
        name = meta.get("name", "")
        doc_ns = meta.get("namespace")

        if doc_ns and doc_ns != proposal.get("namespace"):
            continue

        if kind == "Deployment" and target_deployment and name == target_deployment:
            pod_spec = doc.get("spec", {}).get("template", {}).get("spec", {})
            containers = pod_spec.get("containers", [])

            if action == "remove_node_selector" and "nodeSelector" in pod_spec:
                del pod_spec["nodeSelector"]
                changed = True

            elif action == "set_memory_limit" and value and target_container:
                for c in containers:
                    if c.get("name") == target_container:
                        limits = c.setdefault("resources", {}).setdefault("limits", {})
                        limits["memory"] = value
                        changed = True

            elif action == "set_image" and value and target_container:
                for c in containers:
                    if c.get("name") == target_container:
                        c["image"] = value
                        changed = True

        elif kind == "Service" and target_service and name == target_service:
            if action == "set_service_selector" and isinstance(value, dict):
                doc.setdefault("spec", {})["selector"] = value
                changed = True

    if changed and docs != before:
        with MANIFEST_PATH.open("w", encoding="utf-8") as f:
            yaml.safe_dump_all(docs, f, sort_keys=False)
        return True

    return False


def open_pull_request(branch: str, proposal: dict) -> str:
    action = proposal.get("action", "fix")
    namespace = proposal.get("namespace", "default")
    target = proposal.get("deployment") or proposal.get("service") or "manifest"
    reason = proposal.get("reason", "Automated remediation proposed by agent.")

    title = f"[Agent] {action} on {target} ({namespace})"
    body = (
        f"### Diagnosis & Reason\n{reason}\n\n"
        f"### Target Manifest\n`{MANIFEST_PATH}`\n\n"
        f"### Approved Proposal (`proposal.json`)\n"
        f"```json\n{json.dumps(proposal, indent=2)}\n```\n\n"
        f"---\n*Opened deterministically by `executor.py` after `gate.py` approval.*"
    )

    if subprocess.run(["which", "gh"], capture_output=True).returncode == 0:
        return run(
            [
                "gh", "pr", "create",
                "--title", title,
                "--body", body,
                "--base", BASE_BRANCH,
                "--head", branch,
            ],
            capture=True,
        )

    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if not token:
        raise RuntimeError("Neither `gh` CLI nor GITHUB_TOKEN/GH_TOKEN is set.")

    remote_url = run(["git", "remote", "get-url", "origin"], capture=True)
    repo_slug = remote_url.removesuffix(".git").split("github.com")[-1].lstrip(":/")
    api_url = f"https://api.github.com/repos/{repo_slug}/pulls"

    payload = json.dumps({
        "title": title,
        "body": body,
        "head": branch,
        "base": BASE_BRANCH,
    }).encode("utf-8")

    req = urllib.request.Request(
        api_url,
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(req) as resp:
        return json.loads(resp.read().decode("utf-8"))["html_url"]


def main() -> None:
    proposal = load_proposal()

    if proposal.get("action") == "escalate":
        print(f"Needs a human: {proposal.get('reason')}")
        PROPOSAL_PATH.unlink()
        return

    if run(["git", "status", "--porcelain", "--untracked-files=no"], capture=True):
        sys.exit("Commit or stash your tracked changes first.")

    run(["git", "fetch", "origin", BASE_BRANCH])
    run(["git", "checkout", BASE_BRANCH])
    run(["git", "pull", "--ff-only", "origin", BASE_BRANCH])

    action_slug = proposal.get("action", "fix").replace("_", "-")
    target_slug = proposal.get("deployment") or proposal.get("service") or "target"
    branch = f"agent-{action_slug}-{target_slug}-{int(time.time())}"
    run(["git", "checkout", "-b", branch])

    try:
        if not patch_manifest(proposal):
            print(f"No changes needed or no matching target in {MANIFEST_PATH}.", file=sys.stderr)
            run(["git", "checkout", BASE_BRANCH])
            run(["git", "branch", "-D", branch])
            sys.exit(1)

        run(["git", "add", str(MANIFEST_PATH)])
        run(["git", "commit", "-m", f"fix({proposal.get('namespace', 'default')}): {proposal.get('action')} on {target_slug}"])
        run(["git", "push", "-u", "origin", branch])

        pr_url = open_pull_request(branch, proposal)
        append_gate_log("PR_OPENED", f"pr={pr_url} branch={branch}", proposal)
        PROPOSAL_PATH.unlink()
        print(f"PR opened: {pr_url}")

    finally:
        run(["git", "checkout", BASE_BRANCH])


if __name__ == "__main__":
    main()
