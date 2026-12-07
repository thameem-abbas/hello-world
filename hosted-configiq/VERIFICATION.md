# Janus app-only verification — 2026-12-04

Execution host: csb-woowee. Target: Janus. User authorized image pushes and
ConfigIQ application deployment, but explicitly held dashboard registration.
No action-trail record requested. No source commits or Git publication performed.

## Deployed

- Namespace: `cp-configiq`.
- Deployments: `configiq-ui` 1/1 and `configiq-web` 1/1.
- Both pods admitted by `restricted-v2`.
- Private Quay robot credential installed as `configiq-quay-pull`.
- OAuth proxy protects the web Service; Next.js binds to loopback.
- Route: <https://configiq.apps.psap-de-h200-cluster.ibm.rhperfscale.org>.
- Framing origin: <https://rh-ai.apps.psap-de-h200-cluster.ibm.rhperfscale.org>.

Image repository: `quay.io/rh-ee-thibrahi/rhoai-community-plugin-configiq`.

| Image | Pushed tag | Deployed digest |
| --- | --- | --- |
| UI | `ui-ccf9fededacf` | `sha256:4ff6f2c076e36a9157deaf360c7a81d9fe3720bd74504291ab431b17ba38baa9` |
| Web | `web-9aa278c-af3e8f46967e` | `sha256:88d38960985a737fbb933aa3fed176fe671f5e6839a5dadcdcf3d30820749434` |

Web source: `9aa278c460f79d884094e84335ac2b894d195bdb`.
Plugin derived from starter `dc4ccf600673a715d30f7e28d7a19a8f42f2dffd`;
new code is uncommitted in `hosted-configiq/`. The static UI image identifies
the tested artifact independently of any future Git destination.

The rendered applied resources are retained at
`/tmp/opencode/configiq-janus.json` (no secret values). Regenerate from
`deploy/render.py` using the above digests and origins.

## Passed

- Five deployment/registration invariant tests; plugin typecheck, lint and build.
- Both container builds; local arbitrary UID 12345 with root group,
  dropped capabilities, and no-new-privileges startup checks.
- Server-side dry-run of deployment resources before application.
- Private image pulls and live rollout readiness.
- Unauthenticated GET `/`, `/api/catalog`, `/api/recommend` return OAuth
  redirects, not application responses.
- Route responses include enforcing
  `frame-ancestors 'self' https://rh-ai.apps.psap-de-h200-cluster.ibm.rhperfscale.org`;
  no X-Frame-Options observed on these responses.
- Headless **installed Google Chrome**, with Janus ingress CA in an isolated
  NSS trust store. TLS verification was not disabled.
- kubeadmin OAuth login with only `user:info` and `user:check-access` consent.
- Authenticated `/api/health`: HTTP 200, JSON `status: healthy`.
- Authenticated `/api/catalog`: HTTP 200, two simulators.
- Authenticated `/api/costings/systems`: HTTP 200.
- Browser Calculate action on `/recommend`: HTTP 200 SSE `event: completed`,
  response status completed, simulator aisim, visible sizing recommendation.

Real request: Qwen/Qwen3-32B, H200 SXM, input 2048, output 128,
throughput demand 10 req/s. Response:

```json
{
  "requestId": "size_db02bc4b5775",
  "status": "completed",
  "simulator": "aisim",
  "mode": "agg",
  "totalGpus": 2,
  "tensorParallelSize": 2,
  "targetRps": 10,
  "achievedRps": 17.579,
  "demandMet": true,
  "evaluatedConfigurations": 16,
  "durationMs": 14033
}
```

External catalog endpoints and sizing worked without backend credentials.
This proves the hosted server's external sizing path, not just host-side access.
No local GPU workload was launched by this simulated sizing request.

## Fix found during browser testing

The OAuth proxy automatically emits a Cookie Domain attribute. Chrome rejected
the initial `__Host-configiq` CSRF cookie. Changed to `__Secure-configiq` with
Secure, HttpOnly, SameSite=Lax and the dedicated ConfigIQ hostname as Domain.
Redeployed and confirmed successful login and sizing afterward.

The first sizing harness expected JSON; the app actually streams SSE. Adjusted
the harness to read the stream and confirmed its completed result. No app fix
was required.

## Held / not yet verified

- No `configiq` community registration. Generated community entries remain `[]`.
- No main-dashboard registration-triggered rollout.
- No Module Federation load/shared-dependency compatibility test on the host.
- No embedded Chrome login/cookie/CSP test or real sizing inside the iframe.
- No embedded navigation/refresh, share/clipboard, downloads, storage, resizing,
  or token-isolation network evidence.
- No complete regression check of other dashboard navigation.

Browser helper and screenshot are under `/tmp/opencode/configiq-browser/`.
The helper reads the credential file at runtime; it does not embed its value,
save browser sessions, HARs, traces, or login-page screenshots. The result
screenshot may catch the app's animated counters before they settle; use the
completed response above as the numeric evidence.
