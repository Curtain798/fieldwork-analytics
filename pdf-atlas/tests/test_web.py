"""Contract tests for the local upload interface and its private per-request output."""

import http.client
import io
import json
import re
import threading
import unittest
from pathlib import Path
from unittest import mock
from urllib.parse import quote

from pdfatlas.web import Handler, LocalServer, MAX_UPLOAD


class MemorySocket:
    """Provide a single HTTP exchange without requiring TCP access."""

    def __init__(self):
        self.data = io.BytesIO()

    def sendall(self, data):
        self.data.write(data)

    def makefile(self, mode, *args):
        return io.BytesIO(self.data.getvalue())

    def settimeout(self, timeout):
        pass


class LocalWebTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = LocalServer(0)
        cls.port = cls.server.server_port
        cls.background = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.background.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.background.join(timeout=3)

    def request(self, method, path="/", body=None, headers=None):
        client = http.client.HTTPConnection("127.0.0.1", self.port, timeout=4)
        wire = MemorySocket()
        client.sock = wire
        client.request(method, path, body=body, headers=headers or {})
        request_stream = wire.makefile("rb")
        wire.data = io.BytesIO()
        with mock.patch.object(wire, "makefile", return_value=request_stream):
            Handler(wire, ("127.0.0.1", 0), self.server)
        reply = http.client.HTTPResponse(wire)
        reply.begin()
        return reply.status, dict(reply.getheaders()), reply.read()

    def upload_headers(self):
        return {"Content-Type": "application/pdf", "Origin": f"http://127.0.0.1:{self.port}",
                "X-Atlas-Key": self.server.key}

    def test_ui_has_private_downloads_and_local_token(self):
        status, headers, page = self.request("GET")
        self.assertEqual(status, 200)
        source = page.decode()
        self.assertIn(self.server.key, source)
        self.assertNotIn("NONCE_VALUE", source)
        self.assertIn("sandbox=\"\"", source)
        self.assertIn("URL.revokeObjectURL", source)
        nonce = re.search(r'<script nonce="([^"]+)"', source).group(1)
        self.assertIn(f"'nonce-{nonce}'", headers["Content-Security-Policy"])
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertEqual(self.server.server_address[0], "127.0.0.1")

    def test_only_local_page_can_submit(self):
        self.assertEqual(self.request("GET", headers={"Host": "example.invalid"})[0], 403)
        self.assertEqual(self.request("GET", "/report.html")[0], 404)
        for key, value in [("Origin", "https://example.invalid"), ("X-Atlas-Key", "wrong"),
                           ("Host", "example.invalid")]:
            with self.subTest(key=key):
                headers = self.upload_headers()
                headers[key] = value
                self.assertEqual(self.request("POST", "/analyze", b"x", headers)[0], 403)
        headers = self.upload_headers()
        del headers["Origin"]
        self.assertEqual(self.request("POST", "/analyze", b"x", headers)[0], 403)

    def test_input_bounds_and_busy_response(self):
        cases = [("Content-Type", "text/plain", 415), ("Content-Length", str(MAX_UPLOAD + 1), 413),
                 ("Content-Length", "0", 400), ("X-Atlas-Lang", "not a language", 400),
                 ("X-Atlas-OCR", "disabled", 400), ("X-Atlas-Pages", "1001", 400),
                 ("X-Atlas-Report-Lang", "unknown", 400)]
        for name, val, expected in cases:
            with self.subTest(header=name):
                headers = self.upload_headers()
                headers[name] = val
                self.assertEqual(self.request("POST", "/analyze", b"x", headers)[0], expected)
        self.server.analysis_slot.acquire()
        try:
            self.assertEqual(self.request("POST", "/analyze", b"x", self.upload_headers())[0], 429)
        finally:
            self.server.analysis_slot.release()

    def test_upload_returns_outputs_and_removes_temporary_input(self):
        observed = {}

        def analyze(path, **kwargs):
            observed.update(path=Path(path), original=Path(path).read_bytes(), options=kwargs)
            return {"title": "quarterly", "facts": [], "pages": [], "charts": [], "relations": []}

        with (mock.patch("pdfatlas.pipeline.analyze_pdf", side_effect=analyze),
              mock.patch("pdfatlas.pipeline.numbers_csv", return_value="value\n25\n"),
              mock.patch("pdfatlas.report.render_report", return_value="<h1>Chart report</h1>")):
            headers = self.upload_headers()
            headers.update({"X-Atlas-Name": quote("目录/季度.pdf"), "X-Atlas-Password": quote("秘密"),
                            "X-Atlas-Pages": "4", "X-Atlas-Lang": "chi_sim+eng", "X-Atlas-OCR": "off"})
            status, response_headers, body = self.request("POST", "/analyze", b"%PDF-synthetic", headers)
        self.assertEqual(status, 200)
        self.assertEqual(response_headers["Cache-Control"], "no-store")
        self.assertEqual(observed["original"], b"%PDF-synthetic")
        self.assertFalse(observed["path"].parent.exists())
        self.assertEqual(observed["options"],
                         dict(display_name="季度.pdf", ocr="off", ocr_lang="chi_sim+eng", max_pages=4, password="秘密"))
        parsed = json.loads(body)
        self.assertEqual(parsed["csv"], "value\n25\n")
        self.assertEqual(parsed["evidence"]["title"], "quarterly")
        self.assertIn("Chart report", parsed["html"])

    def test_live_upload_of_example(self):
        client = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
        try:
            try:
                client.connect()
            except PermissionError as error:
                if getattr(error, "winerror", None) == 10013:
                    self.skipTest("This Windows sandbox disallows loopback TCP connections")
                raise
            example = Path(__file__).resolve().parents[1] / "examples" / "quarterly-brief.pdf"
            client.request("POST", "/analyze", body=example.read_bytes(), headers=self.upload_headers())
            response = client.getresponse()
            payload = json.loads(response.read())
            self.assertEqual(response.status, 200, payload.get("error"))
            self.assertGreater(len(payload["evidence"]["charts"]), 0)
            self.assertIn("<html", payload["html"].lower())
        finally:
            client.close()

    def test_real_pdf_generates_linked_outputs_in_one_http_response(self):
        example = Path(__file__).resolve().parents[1] / "examples" / "quarterly-brief.pdf"
        status, headers, body = self.request("POST", "/analyze", example.read_bytes(), self.upload_headers())
        payload = json.loads(body)
        self.assertEqual(status, 200, payload.get("error"))
        self.assertEqual(headers["Content-Type"], "application/json; charset=utf-8")
        self.assertTrue(payload["evidence"]["charts"])
        self.assertTrue(payload["evidence"]["relations"])
        self.assertIn("source_id", payload["csv"])
        self.assertIn("<html", payload["html"].lower())

    def test_chinese_report_with_english_source_and_ocr_language(self):
        from reportlab.pdfgen.canvas import Canvas

        file = io.BytesIO()
        pdf = Canvas(file)
        sentence = "Because delivery costs increased, operating margins declined."
        pdf.drawString(55, 680, sentence)
        pdf.save()
        upload = file.getvalue()
        headers = self.upload_headers()
        headers.update({"X-Atlas-Report-Lang": "zh", "X-Atlas-Lang": "eng", "X-Atlas-OCR": "off"})
        status, _, body = self.request("POST", "/analyze", upload, headers)
        payload = json.loads(body)
        self.assertEqual(status, 200, payload.get("error"))
        self.assertIn('<html lang="zh-CN">', payload["html"])
        self.assertIn("原文页码", payload["html"])
        self.assertIn(sentence, payload["html"])
        self.assertEqual(payload["evidence"]["settings"]["ocr_lang"], "eng")
        headers["X-Atlas-Report-Lang"] = "auto"
        auto = json.loads(self.request("POST", "/analyze", upload, headers)[2])
        self.assertIn('<html lang="en">', auto["html"])
        self.assertEqual(payload["evidence"], auto["evidence"])
        self.assertEqual(payload["csv"], auto["csv"])


if __name__ == "__main__":
    unittest.main()
