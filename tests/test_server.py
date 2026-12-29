"""Basic tests (standard library only): py -m unittest discover -s tests"""
import http.client
import json
import os
import re
import sys
import tempfile
import threading
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

_tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
os.environ["DISK_CLEANER_DATA"] = _tmp.name  # never touch the real data/ folder

import i18n  # noqa: E402
import security  # noqa: E402
import server  # noqa: E402
from http.server import ThreadingHTTPServer  # noqa: E402


class SecurityRulesTest(unittest.TestCase):
    def test_get_requires_loopback_host(self):
        self.assertTrue(security.check_request("GET", {"Host": "127.0.0.1:4567"}, 4567)[0])
        self.assertTrue(security.check_request("GET", {"Host": "localhost:4567"}, 4567)[0])
        self.assertFalse(security.check_request("GET", {"Host": "evil.example:4567"}, 4567)[0])
        self.assertFalse(security.check_request("GET", {}, 4567)[0])

    def test_post_requires_own_origin(self):
        host = {"Host": "127.0.0.1:4567"}
        self.assertFalse(security.check_request("POST", host, 4567)[0])  # no Origin
        self.assertFalse(security.check_request("POST", {**host, "Origin": "https://evil.example"}, 4567)[0])
        self.assertFalse(security.check_request("POST", {**host, "Origin": "null"}, 4567)[0])
        self.assertTrue(security.check_request("POST", {**host, "Origin": "http://127.0.0.1:4567"}, 4567)[0])


class LiveServerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        cls.port = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def request(self, method, path, headers=None, body=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port)
        hdrs = {"Host": f"127.0.0.1:{self.port}", **(headers or {})}
        data = None
        if body is not None:
            data = json.dumps(body)
            hdrs["Content-Type"] = "application/json"
        conn.putrequest(method, path, skip_host=True)
        for k, v in hdrs.items():
            conn.putheader(k, v)
        conn.putheader("Content-Length", str(len(data or "")))
        conn.endheaders(data.encode() if data else None)
        resp = conn.getresponse()
        out = (resp.status, resp.read())
        conn.close()
        return out

    def test_post_without_origin_is_rejected(self):
        status, _ = self.request("POST", "/api/marks", body={"paths": [], "mark": "keep"})
        self.assertEqual(status, 403)

    def test_post_with_foreign_origin_is_rejected(self):
        status, _ = self.request("POST", "/api/marks", {"Origin": "http://evil.example"}, {"paths": [], "mark": "keep"})
        self.assertEqual(status, 403)

    def test_post_with_own_origin_works(self):
        status, body = self.request("POST", "/api/marks", {"Origin": f"http://127.0.0.1:{self.port}"},
                                    {"paths": [], "mark": "keep"})
        self.assertEqual(status, 200)
        self.assertTrue(json.loads(body)["ok"])

    def test_foreign_host_is_rejected(self):  # DNS rebinding
        status, _ = self.request("GET", "/api/status", {"Host": "rebind.example"})
        self.assertEqual(status, 403)

    def test_get_with_own_host_works(self):
        self.assertEqual(self.request("GET", "/api/status")[0], 200)
        self.assertEqual(self.request("GET", "/")[0], 200)

    def test_language_header_is_honoured(self):
        origin = {"Origin": f"http://127.0.0.1:{self.port}"}
        _, en = self.request("POST", "/api/marks", {**origin, "X-Lang": "en"}, {"paths": [], "mark": "bogus"})
        _, pt = self.request("POST", "/api/marks", {**origin, "X-Lang": "pt-BR"}, {"paths": [], "mark": "bogus"})
        self.assertEqual(json.loads(en)["error"], "invalid mark")
        self.assertEqual(json.loads(pt)["error"], "marca inválida")


class TranslationsTest(unittest.TestCase):
    def test_default_is_english(self):
        i18n.set_lang(None)
        self.assertEqual(i18n.t("rule.trash.title"), "Recycle Bin")

    def test_server_keys_match(self):
        self.assertEqual(set(i18n.STRINGS["en"]), set(i18n.STRINGS["pt-BR"]))

    def test_ui_keys_match(self):
        src = open(os.path.join(ROOT, "static", "i18n.js"), encoding="utf-8").read()
        en = src.split("  en: {", 1)[1].split('  "pt-BR": {', 1)[0]
        pt = src.split('  "pt-BR": {', 1)[1]
        keys = lambda block: set(re.findall(r'"([a-z_]+\.[a-z_0-9]+)":', block))
        self.assertTrue(keys(en))
        self.assertEqual(keys(en), keys(pt))

    def test_html_keys_exist(self):
        html = open(os.path.join(ROOT, "static", "index.html"), encoding="utf-8").read()
        src = open(os.path.join(ROOT, "static", "i18n.js"), encoding="utf-8").read()
        for key in re.findall(r'data-i18n(?:-html|-placeholder)?="([^"]+)"', html):
            self.assertIn(f'"{key}":', src, key)


if __name__ == "__main__":
    unittest.main()
