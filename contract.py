"""Contract gate: python contract.py proposal.json (0 allow, 1 reject, 2 error)."""
import json
import re
import sys
from datetime import datetime, timezone

NAMESPACE = "test"
MAX_MI = 512
IMAGE_REPOS = {"nginx", "python"}
CONTAINER_FIELDS = {"namespace", "deployment", "container", "action", "value", "reason"}
FIELDS = {
    "set_memory_limit": CONTAINER_FIELDS,
    "set_image": CONTAINER_FIELDS,
    "set_service_selector": {"namespace", "service", "action", "value", "reason"},
    "remove_node_selector": {"namespace", "deployment", "action", "reason"},
    "escalate": {"namespace", "action", "reason"},
}


class Reject(Exception):
    pass


def need(ok, why):
    if not ok:
        raise Reject(why)


def unique(pairs):
    data = dict(pairs)
    need(len(data) == len(pairs), "duplicate key")
    return data


def load(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f, object_pairs_hook=unique)
    except (OSError, ValueError) as err:
        raise Reject(f"cannot read proposal: {err}")

def parse(text):
    try:
        return json.loads(text, object_pairs_hook=unique)
    except (ValueError, TypeError) as err:
        raise Reject(f"bad JSON: {err}")


def decide(read):
    proposal = None
    try:
        proposal = read()
        import tools
        check(proposal, tools)
        code, result, why = 0, "ALLOW", "within contract"
    except Reject as err:
        code, result, why = 1, "REJECT", str(err)
    except Exception as err:
        code, result, why = 2, "ERROR", repr(err)

    print(f"{result}: {why}")
    try:
        with open("gate.log", "a", encoding="utf-8") as log:
            log.write(json.dumps({"time": datetime.now(timezone.utc).isoformat(),
                                  "result": result, "why": why,
                                  "proposal": proposal}) + "\n")
    except Exception as err:
        print(f"ERROR: cannot write log: {err}")
        code = 2
    return code

def check(p, tools):
    need(isinstance(p, dict), "proposal must be one object")
    action = p.get("action")
    need(isinstance(action, str) and action in FIELDS, "unknown action")
    need(set(p) == FIELDS[action], f"fields must be {sorted(FIELDS[action])}")
    need(p["namespace"] == NAMESPACE, "namespace not allowed")
    for key in ("deployment", "container", "service", "reason"):
        if key in p:
            need(isinstance(p[key], str) and p[key].strip(), f"{key} must be one string")

    if action == "escalate":
        return

    name = p["service"] if action == "set_service_selector" else p["deployment"]
    pods = [x for x in tools.list_pods(NAMESPACE) if (x["labels"] or {}).get("app") == name]
    need(pods, f"no pods found for {name}")

    if action == "set_service_selector":
        value = p["value"]
        need(name in [s["name"] for s in tools.get_services(NAMESPACE)], "no such service")
        need(isinstance(value, dict) and all(isinstance(v, str) for v in value.values()),
             "selector must be string labels")
        need(value.get("app") == name, "selector must target its own app")
        need(any(value.items() <= x["labels"].items() for x in pods), "selector matches no pod")
        return

    pod = tools.get_pod(NAMESPACE, pods[0]["name"])
    if action == "remove_node_selector":
        need(pod["node_selector"], "there is no node selector")
        return

    images = {c["name"]: c["image"] for c in pod["containers"]}
    need(p["container"] in images, "no such container")
    value = p["value"]
    need(isinstance(value, str), "value must be a string")

    if action == "set_memory_limit":
        m = re.fullmatch(r"([1-9][0-9]*)(Mi|Gi)", value)
        need(m, "memory must look like 256Mi")
        mi = int(m[1]) * (1024 if m[2] == "Gi" else 1)
        need(mi <= MAX_MI, f"memory above {MAX_MI}Mi")
    else:
        repo, _, tag = value.partition(":")
        current = images[p["container"]].split(":")[0]
        need(repo in IMAGE_REPOS and repo == current, "image repository not allowed")
        need(re.fullmatch(r"\w[\w.-]*", tag) and tag != "latest", "bad or missing tag")


def main():
    sys.exit(decide(lambda: load(sys.argv[1])))


if __name__ == "__main__":
    main()