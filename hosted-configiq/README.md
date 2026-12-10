# Hosted ConfigIQ for Janus

> **Preserved earlier hosted-plugin proof.** This directory records the earlier
> hosted-plugin integration experiment. The current experimental integration
> and adapter live at
> <https://github.com/thameem-abbas/configiq/tree/feat/rhoai-mode/integrations/rhoai-plugin>,
> with the current verification docs in that repository/branch. The source and
> verification statements below are historical.

Self-contained static remote derived from hello-world
`dc4ccf600673a715d30f7e28d7a19a8f42f2dffd`. Build **this directory**,
not the parent starter. No starter BFF or sample cluster-management UI is
included in the bundle or rendered deployment. Git destination:
`https://github.com/thameem-abbas/hello-world`, branch `task-configiq-hosted`
(parent creating).

ConfigIQ web source: `redhat-performance/configiq`
`9aa278c460f79d884094e84335ac2b894d195bdb`, existing root Containerfile.
No web code changes are required. At that revision `NEXT_PUBLIC_APP_URL` is
documented but not consumed by JS/TS source. Gateway variables are server runtime
configuration; plugin `CONFIGIQ_URL` is compiled into its browser bundle.

## Local checks and builds

```bash
# Replace with the HTTPS origin of your ConfigIQ deployment.
CONFIGIQ_URL=https://configiq.apps.example.com

npm ci
npm run typecheck
npm run lint
npm test
npm run build
podman build --build-arg CONFIGIQ_URL="$CONFIGIQ_URL" \
  -t localhost/configiq-ui:dev -f Containerfile .
```

Build the web image from its separate ConfigIQ task worktree using the existing
Containerfile. Its build metadata script cannot resolve a Git worktree's external
gitdir inside a build context, so `/api/version` may report commit `unknown`.
Record the source revision and local image ID independently; do not claim that
endpoint proves the revision.

Use `ui-<revision>` and `web-<revision>` tags in private repository
`quay.io/rh-ee-thibrahi/rhoai-community-plugin-configiq`. Push requires approval.
After pushing, resolve repository digests and use them for rendering.

## Authentication and secrets

The web pod contains Next.js on **127.0.0.1:3000** and OpenShift oauth-proxy on
8443. Only the proxy is exposed by the Service. Access requires OAuth login plus
SAR permission `*` on cluster-scoped `rbac.authorization.k8s.io/clusterroles`
(satisfied by kubeadmin/cluster-admin). This is a permission check, not a group
membership check. No RBAC grants are created.

Only oauth-proxy mounts its service account credential. Bearer-token delegation,
basic-auth forwarding, user-header forwarding and access-token forwarding are
disabled. The dashboard registration also uses `authorize:false`.

After explicit deployment approval, provision in `cp-configiq`:

- `configiq-quay-pull`: `kubernetes.io/dockerconfigjson`, ideally a read-only
  robot account scoped to the approved repository.
- `configiq-oauth-cookie`: key `secret`, a random base64-encoded 32-byte value.
  Supply through a protected file/secret-management workflow, never Git or
  command-line literal. Keep credentials out of terminal output.

The Service serving-certificate controller provisions `configiq-web-tls`.
The Route uses reencrypt TLS with the service CA; never disable TLS verification.

The existing host registry login can be checked for repository access, but is
not permission to copy that potentially write-capable credential into the
cluster. Obtain a dedicated pull credential or explicit approval for reuse.

## Render and deploy (approval required)

Obtain the **actual final dashboard HTTPS origin** from the browser/gateway;
the legacy dashboard Route can redirect to a different host. Confirm browser
framing policy there before deploying.

```bash
# Replace with the HTTPS origin of your ConfigIQ deployment.
CONFIGIQ_URL=https://configiq.apps.example.com

python3 deploy/render.py \
  --ui-image "$UI_DIGEST_REFERENCE" --web-image "$WEB_DIGEST_REFERENCE" \
  --dashboard-origin "$DASHBOARD_ORIGIN" \
  --web-origin "$CONFIGIQ_URL" \
  > /tmp/opencode/configiq-janus.json
```

Inspect the rendered List before applying. Create the namespace and provision
the two Secrets first, after approval, then:

```bash
cluster-oc janus apply -f /tmp/opencode/configiq-janus.json
cluster-oc janus -n cp-configiq rollout status deployment/configiq-ui --timeout=180s
cluster-oc janus -n cp-configiq rollout status deployment/configiq-web --timeout=300s
```

The upstream app at the chosen revision sets no global CSP/XFO. Route framing
headers apply only to this hosted instance. If a later image adds CSP directives,
preserve them when composing the Route policy instead of overwriting them.
Inspect app, proxy, ingress-controller and final Route headers before acceptance.
OpenShift ingress-controller response actions can override Route actions.

Readiness parses `/api/health` JSON because that endpoint returns 200 even on
backend failure. Startup/liveness only check the local listener, avoiding
restarts during external service outages. Runtime image `/app` is root-group
writable; no fixed UID or special SCC is requested.

## Registration (separate approved shared-dashboard operation)

Janus RHOAI CSV: `rhods-operator.3.6.0`. Verified generated federation ConfigMap
contains dashboard, community, and combined data keys. Dashboard operator image:
`registry.redhat.io/rhoai/odh-dashboard-operator-rhel9@sha256:691bfb5520593aafa09c98202a100cb433ff1b35db2873ce341fd194428a7162`.
Dashboard image:
`registry.redhat.io/rhoai/odh-dashboard-rhel9@sha256:12041d46394bedae78efcf348c079f34f9d31138c070790c90c15762d6ab878c`.

Create `redhat-ods-community-plugins` only if absent and approved.
`python3 deploy/register.py` previews the single-entry operation; `--apply`
performs it. The update uses a resourceVersion test and preserves sibling
entries; conflicts require rereading/review, not automatic overwrite.
The tool refuses to replace a differently configured `configiq` remote.

After verifying the installed controller's Deployment-event trigger and
coordinating the window, an approved trigger is:

```bash
cluster-oc janus -n redhat-ods-applications annotate deployment/rhods-dashboard \
  configiq.community/reconcile="$(date -u +%Y-%m-%dT%H:%M:%SZ)" --overwrite
cluster-oc janus -n redhat-ods-applications rollout status deployment/rhods-dashboard --timeout=300s
```

Observe the generated community entry, combined entry and pod-template hash
change before treating rollout success as proof of registration.
Never edit generated federation-config or replace existing sibling entries.

## Chrome acceptance

1. Log into dashboard and separately into ConfigIQ in a top-level tab. OAuth
   login pages may refuse iframe embedding. The wrapper includes a sign-in link
   and explicit iframe reload button. Both origins should remain HTTPS siblings
   under the cluster apps domain; cookies use the ConfigIQ host as their Domain
   (not the shared apps parent), with Secure, HttpOnly, Lax and the `__Secure-`
   prefix. This proxy emits Domain, so the `__Host-` prefix is incompatible.
2. Confirm one ConfigIQ nav item, direct route/refresh, remoteEntry/chunks and
   compatible React/PatternFly shared modules.
3. Confirm actual iframe content and no CSP/XFO refusal; an HTTP 200 or iframe
   load event alone is insufficient.
4. Run a real sizing request through browser -> hosted app -> external service;
   check catalog/pricing, internal navigation, settings, share/clipboard,
   downloads and resizing.
5. Verify unauthenticated Route/Service access cannot reach application APIs,
   no dashboard tokens reach the web app/backend, and other dashboard pages
   and community entries still work. Keep sanitized evidence only.

## Cleanup (only when requested)

Preview `python3 deploy/register.py --remove`, then use `--remove --apply`
when approved. Trigger reconciliation and verify dashboard health first.
Delete only deployments/services `configiq-ui` and `configiq-web`, Route
`configiq`, ConfigMap `configiq-web`, service accounts `configiq-ui` and
`configiq-web`, and the three named Secrets in `cp-configiq`.
Keep shared namespaces and sibling registrations. No force deletion.

## Current acceptance state

App-only deployment and authenticated Chrome sizing passed on Janus.
Both images are pushed and both Deployments are ready under restricted-v2.
Dashboard registration/rollout is explicitly on hold; embedded browser checks
have not run. See `VERIFICATION.md` for versions, evidence and remaining checks.
