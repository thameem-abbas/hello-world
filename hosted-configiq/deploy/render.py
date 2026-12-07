"""Render only; never accesses the cluster or credentials."""
import argparse
import json
import re
from urllib.parse import urlsplit

NAMESPACE = "cp-configiq"
OAUTH_IMAGE = "registry.redhat.io/openshift4/ose-oauth-proxy-rhel9@sha256:b458074dfc13f42416940cb6050a996ec8b93716938925c7478ed0862628e969"


def origin(value):
    parsed = urlsplit(value)
    if (parsed.scheme != "https" or not parsed.hostname or parsed.username
            or parsed.password or parsed.path not in ("", "/")
            or parsed.query or parsed.fragment or parsed.port not in (None, 443)
            or not re.fullmatch(r"[a-z0-9.-]+", parsed.hostname)):
        raise ValueError("Expected an HTTPS origin without credentials or path")
    return "https://" + parsed.hostname


def resource(kind, name, spec=None, api="v1", **extra):
    obj = {"apiVersion": api, "kind": kind,
           "metadata": {"name": name, "namespace": NAMESPACE,
                        "labels": {"app.kubernetes.io/part-of": "configiq"}}}
    if spec is not None:
        obj["spec"] = spec
    obj.update(extra)
    return obj


def render(ui_image, web_image, dashboard_origin, web_origin):
    dashboard_origin, web_origin = origin(dashboard_origin), origin(web_origin)
    for image in (ui_image, web_image):
        if not re.fullmatch(r"quay.io/rh-ee-thibrahi/rhoai-community-plugin-configiq@sha256:[0-9a-f]{64}", image):
            raise ValueError("Use a resolved digest in the approved private Quay repository")
    security = {"allowPrivilegeEscalation": False, "capabilities": {"drop": ["ALL"]},
                "runAsNonRoot": True, "seccompProfile": {"type": "RuntimeDefault"}}
    ui = {"name": "ui", "image": ui_image, "ports": [{"name": "http", "containerPort": 8080}],
          "securityContext": security,
          "resources": {"requests": {"cpu": "50m", "memory": "64Mi"},
                        "limits": {"cpu": "500m", "memory": "256Mi"}}}
    for probe in ("readinessProbe", "livenessProbe", "startupProbe"):
        ui[probe] = {"httpGet": {"path": "/remoteEntry.js", "port": "http"},
                     "periodSeconds": 10, "timeoutSeconds": 3, "failureThreshold": 30 if probe == "startupProbe" else 3}
    # Exec probes reach loopback. Backend outages affect readiness, not liveness.
    health = ("require('http').get('http://127.0.0.1:3000/api/health',r=>{"
              "let b='';r.on('data',c=>b+=c);r.on('end',()=>{try{"
              "process.exit(r.statusCode===200&&JSON.parse(b).status==='healthy'?0:1)"
              "}catch{process.exit(1)}})}).on('error',()=>process.exit(1))")
    alive = ("const s=require('net').connect(3000,'127.0.0.1',()=>{s.end();process.exit(0)});"
             "s.on('error',()=>process.exit(1))")
    web = {"name": "web", "image": web_image, "securityContext": security,
           "env": [{"name": "HOSTNAME", "value": "127.0.0.1"}, {"name": "PORT", "value": "3000"}],
           "envFrom": [{"configMapRef": {"name": "configiq-web"}}],
           "resources": {"requests": {"cpu": "250m", "memory": "512Mi"},
                         "limits": {"cpu": "2", "memory": "2Gi"}},
           "readinessProbe": {"exec": {"command": ["node", "-e", health]}, "periodSeconds": 30, "timeoutSeconds": 8},
           "livenessProbe": {"exec": {"command": ["node", "-e", alive]}, "periodSeconds": 30, "timeoutSeconds": 3},
           "startupProbe": {"exec": {"command": ["node", "-e", alive]}, "periodSeconds": 5,
                            "timeoutSeconds": 3, "failureThreshold": 60}}
    proxy = {
        "name": "oauth-proxy", "image": OAUTH_IMAGE, "securityContext": security,
        "args": [
            "--provider=openshift", "--openshift-service-account=configiq-web",
            '--openshift-sar={"group":"rbac.authorization.k8s.io","resource":"clusterroles","verb":"*"}',
            "--https-address=:8443", "--http-address=", "--upstream=http://127.0.0.1:3000",
            "--upstream-timeout=120s", "--tls-cert=/etc/tls/tls.crt", "--tls-key=/etc/tls/tls.key",
            # oauth-proxy emits Domain even when no cookie-domain is configured.
            # Chrome rejects __Host- cookies with Domain; __Secure- is compatible.
            "--cookie-secret-file=/etc/cookie/secret", "--cookie-name=__Secure-configiq",
            "--cookie-secure=true", "--cookie-httponly=true", "--cookie-samesite=lax",
            "--pass-access-token=false", "--pass-user-bearer-token=false",
            "--pass-basic-auth=false", "--pass-user-headers=false",
            "--request-logging=false", "--skip-provider-button=true",
            "--redirect-url=" + web_origin + "/oauth/callback",
        ],
        "ports": [{"name": "https", "containerPort": 8443}],
        "resources": {"requests": {"cpu": "50m", "memory": "64Mi"},
                      "limits": {"cpu": "500m", "memory": "256Mi"}},
        "volumeMounts": [
            {"name": "tls", "mountPath": "/etc/tls", "readOnly": True},
            {"name": "cookie", "mountPath": "/etc/cookie", "readOnly": True},
            {"name": "oauth-token", "mountPath": "/var/run/secrets/kubernetes.io/serviceaccount", "readOnly": True},
        ],
        "readinessProbe": {"httpGet": {"scheme": "HTTPS", "path": "/oauth/healthz", "port": "https"}},
        "livenessProbe": {"httpGet": {"scheme": "HTTPS", "path": "/oauth/healthz", "port": "https"}},
    }
    items = [{"apiVersion": "v1", "kind": "Namespace", "metadata": {"name": NAMESPACE}}]
    for name in ("configiq-ui", "configiq-web"):
        sa = resource("ServiceAccount", name, automountServiceAccountToken=False,
                      imagePullSecrets=[{"name": "configiq-quay-pull"}])
        if name == "configiq-web":
            sa["metadata"]["annotations"] = {
                "serviceaccounts.openshift.io/oauth-redirectreference.primary":
                    json.dumps({"kind": "OAuthRedirectReference", "apiVersion": "v1",
                                "reference": {"kind": "Route", "name": "configiq"}})}
        items.append(sa)
    items.append(resource("ConfigMap", "configiq-web", data={
        "AISIMULATORS_GATEWAY_URL": "https://aisimulators.configiq.dev",
        "AISIMULATORS_TIMEOUT_SECONDS": "90",
        "AICOSTINGS_GATEWAY_URL": "https://aicostings.configiq.dev",
        "AICOSTINGS_TIMEOUT_SECONDS": "30",
        "NEXT_TELEMETRY_DISABLED": "1",
    }))
    for name, containers in (("configiq-ui", [ui]), ("configiq-web", [web, proxy])):
        pod = {"serviceAccountName": name, "automountServiceAccountToken": False, "containers": containers}
        if name == "configiq-web":
            pod["volumes"] = [
                {"name": "tls", "secret": {"secretName": "configiq-web-tls"}},
                {"name": "cookie", "secret": {"secretName": "configiq-oauth-cookie"}},
                {"name": "oauth-token", "projected": {"sources": [
                    {"serviceAccountToken": {"path": "token", "expirationSeconds": 3600}},
                    {"configMap": {"name": "kube-root-ca.crt", "items": [{"key": "ca.crt", "path": "ca.crt"}]}},
                    {"downwardAPI": {"items": [{"path": "namespace", "fieldRef": {"fieldPath": "metadata.namespace"}}]}},
                ]}},
            ]
        items.append(resource("Deployment", name, {
            "replicas": 1, "selector": {"matchLabels": {"app": name}},
            "template": {"metadata": {"labels": {"app": name}}, "spec": pod},
        }, api="apps/v1"))
        svc = resource("Service", name, {"selector": {"app": name}, "ports": [
            {"name": "http" if name == "configiq-ui" else "https",
             "port": 8080 if name == "configiq-ui" else 8443,
             "targetPort": "http" if name == "configiq-ui" else "https"}]})
        if name == "configiq-web":
            svc["metadata"]["annotations"] = {"service.beta.openshift.io/serving-cert-secret-name": "configiq-web-tls"}
        items.append(svc)
    route = resource("Route", "configiq", {
        "host": urlsplit(web_origin).hostname, "to": {"kind": "Service", "name": "configiq-web"},
        "port": {"targetPort": "https"}, "tls": {"termination": "reencrypt", "insecureEdgeTerminationPolicy": "Redirect"},
        "httpHeaders": {"actions": {"response": [
            {"name": "Content-Security-Policy", "action": {"type": "Set", "set": {
                "value": "frame-ancestors 'self' " + dashboard_origin}}},
            {"name": "X-Frame-Options", "action": {"type": "Delete"}},
        ]}},
    }, api="route.openshift.io/v1")
    route["metadata"]["annotations"] = {"haproxy.router.openshift.io/timeout": "120s"}
    items.append(route)
    return {"apiVersion": "v1", "kind": "List", "items": items}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("ui-image", "web-image", "dashboard-origin", "web-origin"):
        parser.add_argument("--" + name, required=True)
    args = parser.parse_args()
    print(json.dumps(render(args.ui_image, args.web_image, args.dashboard_origin, args.web_origin), indent=2))
