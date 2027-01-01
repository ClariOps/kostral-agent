"""Read-only cluster tools. Only list/read calls belong in this file."""
from kubernetes import client, config

config.load_kube_config()
core = client.CoreV1Api()
discovery = client.DiscoveryV1Api()
me = client.AuthenticationV1Api().create_self_subject_review(client.V1SelfSubjectReview())
print("Running as:", me.status.user_info.username)

def _state(state):
    if not state:
        return None
    if state.waiting:
        return {"waiting": state.waiting.reason}
    if state.terminated:
        return {"terminated": state.terminated.reason, "exit_code": state.terminated.exit_code}
    if state.running:
        return {"running": True}


def list_pods(ns):
    return [{
        "name": p.metadata.name,
        "labels": p.metadata.labels,
        "phase": p.status.phase,
        "containers": [{"name": c.name, "ready": c.ready, "restarts": c.restart_count,
                        "state": _state(c.state), "last_state": _state(c.last_state)}
                       for c in (p.status.container_statuses or [])],
        
    } for p in core.list_namespaced_pod(ns).items]


def get_pod(ns, name):
    p = core.read_namespaced_pod(name, ns)
    statuses = {c.name: c for c in (p.status.container_statuses or [])}
    containers = []
    for c in p.spec.containers:
        s = statuses.get(c.name)
        containers.append({
            "name": c.name, "image": c.image, "command": c.command,
            "resources": c.resources.to_dict() if c.resources else None,
            "ports": [x.container_port for x in (c.ports or [])],
            "state": _state(s.state) if s else None,
            "last_state": _state(s.last_state) if s else None,
        })
    return {"node_selector": p.spec.node_selector, "node": p.spec.node_name,
            "containers": containers}


def get_events(ns):
    return [{"object": f"{e.involved_object.kind}/{e.involved_object.name}",
             "type": e.type, "reason": e.reason, "message": e.message, "count": e.count}
            for e in core.list_namespaced_event(ns).items]


def get_services(ns):
    result = []
    for svc in core.list_namespaced_service(ns).items:
        slices = discovery.list_namespaced_endpoint_slice(
            ns, label_selector=f"kubernetes.io/service-name={svc.metadata.name}").items
        result.append({
            "name": svc.metadata.name,
            "selector": svc.spec.selector,
            "ports": [{"port": p.port, "target_port": p.target_port} for p in (svc.spec.ports or [])],
            "endpoints": [{"addresses": e.addresses, "ready": e.conditions.ready}
                          for s in slices for e in (s.endpoints or [])],
        })
    return result


def get_nodes(ns):
    return [{"name": n.metadata.name, "labels": n.metadata.labels,
             "allocatable": n.status.allocatable,
             "taints": [t.to_dict() for t in (n.spec.taints or [])]}
            for n in core.list_node().items]
