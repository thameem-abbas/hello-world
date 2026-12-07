"""Optimistic, single-entry registration on Janus. Preview unless --apply."""
import argparse
import json
import subprocess

OC = ["cluster-oc", "janus", "--request-timeout=30s"]
NAMESPACE = "redhat-ods-community-plugins"
NAME = "community-plugins-config"
ENTRY = json.dumps({"backend": {
    "remoteEntry": "/remoteEntry.js", "authorize": False, "tls": False,
    "service": {"name": "configiq-ui", "namespace": "cp-configiq", "port": 8080},
}}, separators=(",", ":"))


def entry_patch(config, remove=False):
    data = config.get("data", {})
    operations = [{"op": "test", "path": "/metadata/resourceVersion",
                   "value": config["metadata"]["resourceVersion"]}]
    if remove:
        if "configiq" not in data:
            return []
        # Refuse to remove another installer's differently configured remote.
        if json.loads(data["configiq"]) != json.loads(ENTRY):
            raise ValueError("Existing configiq entry differs; inspect before removal")
        operations.append({"op": "remove", "path": "/data/configiq"})
    else:
        if "configiq" in data:
            if json.loads(data["configiq"]) != json.loads(ENTRY):
                raise ValueError("Remote configiq is already registered differently")
            return []
        if config.get("data") is None:
            operations.append({"op": "add", "path": "/data", "value": {}})
        operations.append({"op": "add", "path": "/data/configiq", "value": ENTRY})
    return operations


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--remove", action="store_true")
    args = parser.parse_args()
    result = subprocess.run(OC + ["get", "configmap", NAME, "-n", NAMESPACE,
                                 "--ignore-not-found", "-o", "json"], check=True, capture_output=True, text=True)
    if not result.stdout.strip():
        if args.remove:
            print("Registration already absent")
            return
        manifest = {"apiVersion": "v1", "kind": "ConfigMap",
                    "metadata": {"name": NAME, "namespace": NAMESPACE}, "data": {"configiq": ENTRY}}
        print(json.dumps(manifest, indent=2))
        if args.apply:
            # Namespace must have been explicitly provisioned/approved first.
            # Create, never apply a stale snapshot over sibling entries.
            subprocess.run(OC + ["create", "-f", "-"], input=json.dumps(manifest), text=True, check=True)
    else:
        operations = entry_patch(json.loads(result.stdout), args.remove)
        print(json.dumps(operations, indent=2))
        if args.apply and operations:
            subprocess.run(OC + ["patch", "configmap", NAME, "-n", NAMESPACE,
                                 "--type=json", "-p", json.dumps(operations)], check=True)
    print("Registration only. After approval, trigger the verified main-dashboard reconciliation event.")


if __name__ == "__main__":
    main()
