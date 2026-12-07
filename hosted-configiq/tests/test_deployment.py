import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "deploy"))
from render import render, origin
from register import entry_patch, ENTRY

IMAGE = "quay.io/rh-ee-thibrahi/rhoai-community-plugin-configiq@sha256:" + "a" * 64


class DeploymentTests(unittest.TestCase):
    def setUp(self):
        self.items = render(IMAGE, IMAGE, "https://dashboard.example", "https://configiq.example")["items"]

    def get(self, kind, name):
        return next(x for x in self.items if x["kind"] == kind and x["metadata"]["name"] == name)

    def test_no_unauthenticated_service_path_to_web(self):
        pod = self.get("Deployment", "configiq-web")["spec"]["template"]["spec"]
        web, proxy = pod["containers"]
        self.assertIn({"name": "HOSTNAME", "value": "127.0.0.1"}, web["env"])
        self.assertNotIn("ports", web)
        self.assertNotIn("volumeMounts", web)
        self.assertFalse(pod["automountServiceAccountToken"])
        self.assertEqual(self.get("Service", "configiq-web")["spec"]["ports"][0]["targetPort"], "https")
        self.assertIn("--pass-access-token=false", proxy["args"])
        self.assertIn("--pass-user-bearer-token=false", proxy["args"])
        self.assertIn("--cookie-name=__Secure-configiq", proxy["args"])
        self.assertFalse(any("skip-auth" in arg for arg in proxy["args"]))
        self.assertIn("JSON.parse(b).status==='healthy'", web["readinessProbe"]["exec"]["command"][-1])
        self.assertNotIn("/api/health", web["livenessProbe"]["exec"]["command"][-1])

    def test_private_pulls_and_no_fixed_uid(self):
        for name in ("configiq-web", "configiq-ui"):
            sa = self.get("ServiceAccount", name)
            self.assertEqual(sa["imagePullSecrets"], [{"name": "configiq-quay-pull"}])
            pod = self.get("Deployment", name)["spec"]["template"]["spec"]
            for container in pod["containers"]:
                self.assertNotIn("runAsUser", container["securityContext"])
                self.assertFalse(container["securityContext"]["allowPrivilegeEscalation"])

    def test_framing_and_tls(self):
        route = self.get("Route", "configiq")["spec"]
        self.assertEqual(route["tls"]["termination"], "reencrypt")
        headers = route["httpHeaders"]["actions"]["response"]
        self.assertEqual(headers[0]["action"]["set"]["value"], "frame-ancestors 'self' https://dashboard.example")
        self.assertEqual(headers[1]["action"]["type"], "Delete")

    def test_reject_unsafe_origins_and_mutable_images(self):
        for value in ("http://example.com", "https://user:secret@example.com", "https://example.com/path",
                      "https://example.com?x=y", "https://example.com/#hash", "https://example.com:8443"):
            with self.assertRaises(ValueError):
                origin(value)
        with self.assertRaises(ValueError):
            render("image:latest", IMAGE, "https://dashboard.example", "https://configiq.example")

    def test_registration_preserves_siblings_and_tests_version(self):
        config = {"metadata": {"resourceVersion": "42"}, "data": {"configiqGpuTest": '{"backend":{}}'}}
        before = copy.deepcopy(config)
        patch = entry_patch(config)
        self.assertEqual(config, before)
        self.assertEqual(patch[0], {"op": "test", "path": "/metadata/resourceVersion", "value": "42"})
        self.assertEqual(patch[1]["path"], "/data/configiq")
        self.assertEqual(len(patch), 2)
        config["data"]["configiq"] = ENTRY
        self.assertEqual(entry_patch(config), [])
        self.assertEqual(entry_patch(config, True)[1], {"op": "remove", "path": "/data/configiq"})
        config["data"]["configiq"] = '{"backend":{}}'
        with self.assertRaises(ValueError):
            entry_patch(config)
        with self.assertRaises(ValueError):
            entry_patch(config, True)


if __name__ == "__main__":
    unittest.main()
