import json
from pathlib import Path

import contract

FIELDS = ("namespace", "deployment", "container", "service", "value", "reason")

PROPOSE = {
    "type": "function",
    "function": {
        "name": "propose",
        "description": (
            "Submit one change. Include ONLY the fields listed for your chosen action: "
            "set_memory_limit or set_image -> action, namespace, deployment, container, value, reason; "
            "set_service_selector -> action, namespace, service, value, reason; "
            "remove_node_selector -> action, namespace, deployment, reason; "
            "escalate -> action, namespace, reason."
        ),
        "parameters": {
            "type": "object",
            "required": ["action", "namespace", "reason"],
            "properties": {
                "action": {"type": "string", "enum": list(contract.FIELDS)},
                **{f: {"type": "string"} for f in FIELDS},
                "value": {"type": "string", "description": "256Mi, image:tag, or app=name"},
            },
        },
    },
}

class Gate:
    def __init__(self, handlers, namespace):
        self.handlers, self.namespace = handlers, namespace
        self.have_read = False
        Path("proposal.json").unlink(missing_ok=True)

    def call(self, name, raw):
        """Returns (output, exit_code). exit_code is None for reads."""
        if name == "propose":
            return None, self._propose(raw)
        output = self.handlers[name](self.namespace, **contract.parse(raw or "{}"))
        self.have_read = True
        return json.dumps(output, default=str), None

    def _propose(self, raw):
        saved = {}

        def read():
            contract.need(self.have_read, "propose before any read")
            p = {k: v for k, v in contract.parse(raw).items() if v not in (None, "")}

            contract.need(isinstance(p, dict), "proposal must be one object")
            if p.get("action") == "set_service_selector" and isinstance(p.get("value"), str):
                key, _, val = p["value"].partition("=")
                p["value"] = {key: val}
            saved.update(p)
            return p

        code = contract.decide(read)
        if code == 0:
            Path("proposal.json").write_text(json.dumps(saved, indent=2))
        return code