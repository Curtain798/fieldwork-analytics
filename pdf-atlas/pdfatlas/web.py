"""A loopback-only upload form for PDF Atlas. Each response belongs to its requester."""

import json
import re
import secrets
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote


MAX_UPLOAD = 32 * 1024 * 1024
DEFAULT_PAGES = 100
MAX_WEB_PAGES = 1000

PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>PDF Atlas · Local workspace</title>
<style>
:root{color-scheme:light;--ink:#162e29;--muted:#4e625c;--line:#c5d0c6;--paper:#fafbf6;--green:#21513f;--gold:#bb752d}
*{box-sizing:border-box}body{margin:0;background:#e9eee6;color:var(--ink);font:16px/1.55 Inter,"Segoe UI",Arial,sans-serif}
main{max-width:1100px;margin:0 auto;padding:0 28px 52px}.mast{display:flex;justify-content:space-between;align-items:center;border-bottom:1px solid #94aa9d;padding:22px 0 15px}
.brand{font-weight:750;font-size:1.2rem;letter-spacing:-.035em}.local{font-size:.82rem;color:var(--muted)}
.intro{padding:36px 0 21px}.intro h1{font:500 clamp(2.4rem,6vw,4.5rem)/1.08 Georgia,serif;letter-spacing:-.055em;margin:0 0 12px}.intro p{margin:0;color:var(--muted)}
form{background:var(--paper);padding:clamp(16px,4vw,32px);border:1px solid var(--line);border-top:4px solid var(--green);border-radius:5px}
.file{border:1.5px dashed #819889;border-radius:4px;padding:18px;background:#f3f6ee;display:block}.file strong{display:block;margin-bottom:9px;font-size:1.05rem}input[type=file]{font:inherit;max-width:100%}
input[type=file]::file-selector-button{padding:6px 14px;border:1px solid #adc0b4;border-radius:4px;background:white;color:var(--green);margin-right:10px;cursor:pointer}
small{display:block;color:var(--muted);font-size:.83rem;margin-top:7px}details{margin:16px 0}summary{width:fit-content;cursor:pointer;font-weight:600;color:var(--green)}
.fields{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(185px,100%),1fr));gap:12px;margin-top:12px}
.fields label{display:flex;flex-direction:column;gap:4px;font-size:.85rem;color:var(--muted)}.fields input,.fields select{border:1px solid #a4b5a8;border-radius:3px;background:white;color:var(--ink);font:inherit;padding:9px;min-width:0}
button,.dl a{display:inline-block;border-radius:4px;font:600 .95rem/1.4 Inter,"Segoe UI",sans-serif;text-decoration:none;padding:10px 15px}
button{cursor:pointer;color:#fff;background:var(--green);border:1px solid var(--green)}button:disabled{opacity:.65;cursor:progress}.dl a{border:1px solid #a4b5a8;color:var(--green);background:white}.dl{display:flex;gap:7px;flex-wrap:wrap}
:focus-visible{outline:3px solid var(--gold);outline-offset:3px}.status{margin:12px 0 0}.status:empty{display:none}.error{color:#963319}
.result{margin:26px 0}.result h2{font:500 2rem/1.15 Georgia,serif;margin:0 0 12px}.result iframe{width:100%;height:min(80vh,1000px);min-height:400px;border:1px solid var(--line);border-radius:4px;background:#fff;margin-top:15px}
@media(max-width:560px){main{padding:0 14px 28px}.intro{padding:26px 0 16px}.local{font-size:.72rem}.result iframe{min-height:300px}}
</style></head><body><main>
<header class="mast"><span class="brand">PDF Atlas</span><span class="local">Local workspace · 本机处理</span></header>
<div class="intro"><h1>Visualize a PDF</h1><p>Trace every chart and text relationship back to its page. 图表和文本关系均可回查原文。</p></div>
<form id="form"><label class="file"><strong>Choose a PDF · 选择文档</strong><input id="pdf" type="file" accept="application/pdf,.pdf" required><small>Up to 32 MiB. Files are processed on this computer. 浏览器入口支持单个 PDF，最大 32 MiB。</small></label>
<details><summary>Reading options · 读取设置</summary><div class="fields">
<label>Report language · 报告界面语言<select id="reportLang"><option value="auto">Auto · 自动</option><option value="zh">中文</option><option value="en">English</option></select></label>
<label>OCR · 扫描页识别<select id="ocr"><option value="auto">Automatic · 自动</option><option value="off">Off · 关闭</option><option value="always">Always · 每页执行</option></select></label>
<label>OCR languages · 识别语言<input id="lang" value="eng" maxlength="100" placeholder="chi_sim+eng" autocomplete="off"><small>For Chinese use chi_sim+eng with the corresponding Tesseract language packs.</small></label>
<label>Maximum pages · 最多读取页数<input id="pages" type="number" value="100" min="1" max="1000" required></label>
<label>PDF password · 文档密码<input id="pw" type="password" autocomplete="off" maxlength="256" placeholder="Optional · 可选"></label>
</div></details>
<button id="submit" type="submit">Analyze PDF · 开始分析</button><p class="status" id="status" role="status" aria-live="polite"></p>
</form><section class="result" id="result" hidden aria-labelledby="result-title"><h2 id="result-title">Analysis · 分析结果</h2>
<nav class="dl" aria-label="Download results"><a id="html">Report · HTML</a><a id="json">Evidence · JSON</a><a id="csv">Numbers · CSV</a></nav>
<iframe id="viewer" title="Evidence-linked report · 证据报告" sandbox="" referrerpolicy="no-referrer"></iframe></section>
</main><script nonce="NONCE_VALUE">
const el = id => document.getElementById(id);
const urls = [];
function clearResults() {
  el("viewer").removeAttribute("src");
  el("result").hidden = true;
  ["html","json","csv"].forEach(id => el(id).removeAttribute("href"));
  urls.splice(0).forEach(url => URL.revokeObjectURL(url));
}
function downloadLink(id, content, type, name) {
  const url = URL.createObjectURL(new Blob([content], {type}));
  urls.push(url);
  el(id).href = url;
  el(id).download = name;
  return url;
}
function status(message, error = false) {
  el("status").textContent = message;
  el("status").classList.toggle("error", error);
}
el("pdf").addEventListener("change", () => {clearResults(); status("");});
el("form").addEventListener("submit", async event => {
  event.preventDefault();
  clearResults();
  const file = el("pdf").files[0];
  if (!file) return;
  if (!file.size || file.size > 32 * 1024 * 1024) {
    status("Choose a nonempty PDF of up to 32 MiB. 请选择 32 MiB 以内的非空 PDF。", true);
    return;
  }
  el("submit").disabled = el("pdf").disabled = true;
  status("Reading pages and checking evidence… 正在提取内容并核对证据。");
  try {
    const response = await fetch("/analyze", {method:"POST", headers:{
      "Content-Type":"application/pdf","X-Atlas-Key":"ACCESS_KEY",
      "X-Atlas-Name":encodeURIComponent(file.name),"X-Atlas-OCR":el("ocr").value,
      "X-Atlas-Lang":el("lang").value,"X-Atlas-Report-Lang":el("reportLang").value,"X-Atlas-Pages":el("pages").value,
      "X-Atlas-Password":encodeURIComponent(el("pw").value)
    }, body:file});
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.error || "Could not analyze the PDF.");
    const stem = file.name.replace(/\.pdf$/i, "") || "document";
    const html = downloadLink("html",payload.html,"text/html;charset=utf-8",stem+"-report.html");
    downloadLink("json",JSON.stringify(payload.evidence,null,2),"application/json",stem+"-evidence.json");
    downloadLink("csv",payload.csv,"text/csv;charset=utf-8",stem+"-numbers.csv");
    el("viewer").src = html;
    el("result").hidden = false;
    status("Report ready. 报告已生成。");
    el("result").scrollIntoView({block:"start"});
  } catch (error) { status(error.message || "Analysis failed. 分析失败。", true); }
  finally { el("submit").disabled = el("pdf").disabled = false; el("pw").value = ""; }
});
</script></body></html>"""


class RequestError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


class LocalServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, port):
        self.key = secrets.token_urlsafe(32)
        self.analysis_slot = threading.BoundedSemaphore(1)
        super().__init__(("127.0.0.1", port), Handler)


class Handler(BaseHTTPRequestHandler):
    server_version = "PDFAtlas"

    def setup(self):
        super().setup()
        self.connection.settimeout(45)

    def log_message(self, format, *args):
        # Source filenames, credentials and report content stay out of request logs.
        pass

    def reply(self, status, body, content_type="application/json; charset=utf-8", policy=None):
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False, allow_nan=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy", policy or "default-src 'none'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(body)

    def local_host(self):
        port = self.server.server_port
        allowed = {f"127.0.0.1:{port}", f"localhost:{port}"}
        if port == 80:
            allowed.update(("127.0.0.1", "localhost"))
        hosts = self.headers.get_all("Host", [])
        return hosts[0] if len(hosts) == 1 and hosts[0] in allowed else None

    def do_GET(self):
        if not self.local_host():
            self.reply(403, {"error": "A loopback Host is required."})
            return
        if self.path != "/":
            self.reply(404, {"error": "Unknown path."})
            return
        nonce = secrets.token_urlsafe(18)
        page = PAGE.replace("NONCE_VALUE", nonce).replace("ACCESS_KEY", self.server.key)
        # X-Frame-Options protects the workspace. Blob reports inherit this policy
        # and need to render inside the workspace's sandboxed viewer.
        policy = ("default-src 'none'; style-src 'unsafe-inline'; connect-src 'self'; frame-src blob:; "
                  f"script-src 'nonce-{nonce}'; base-uri 'none'; form-action 'none'")
        self.reply(200, page.encode(), "text/html; charset=utf-8", policy)

    def do_POST(self):
        try:
            host = self.local_host()
            if (not host or self.headers.get_all("Origin") != [f"http://{host}"]
                    or self.headers.get_all("X-Atlas-Key") != [self.server.key]):
                raise RequestError(403, "Open the local PDF Atlas page to submit a document.")
            if self.path != "/analyze":
                raise RequestError(404, "Unknown path.")
            if self.headers.get_all("Transfer-Encoding"):
                raise RequestError(400, "Send the PDF with a fixed content length.")
            if self.headers.get_all("Content-Type") != ["application/pdf"]:
                raise RequestError(415, "Select a PDF file.")
            lengths = self.headers.get_all("Content-Length", [])
            if len(lengths) != 1 or not re.fullmatch(r"[0-9]{1,12}", lengths[0]):
                raise RequestError(411, "Send one valid content length.")
            size = int(lengths[0])
            if size > MAX_UPLOAD:
                raise RequestError(413, "The browser accepts files up to 32 MiB. Use the CLI for larger files.")
            if not size:
                raise RequestError(400, "The file is empty.")
            report_language = self.headers.get_all("X-Atlas-Report-Lang", ["auto"])
            if len(report_language) != 1 or report_language[0] not in {"auto", "zh", "en"}:
                raise RequestError(400, "Select Auto, 中文 or English for the report language.")
            options = self.options()
            if not self.server.analysis_slot.acquire(blocking=False):
                raise RequestError(429, "An analysis is running. Try again when it finishes.")
            try:
                self.reply(200, self.process(size, options, report_language[0]))
            finally:
                self.server.analysis_slot.release()
        except RequestError as error:
            self.reply(error.status, {"error": str(error)})
        except (BrokenPipeError, ConnectionResetError):
            pass
        except TimeoutError:
            self.reply(408, {"error": "Upload timed out. Please retry."})

    def options(self):
        mode = self.headers.get("X-Atlas-OCR", "auto")
        if mode not in {"auto", "off", "always"}:
            raise RequestError(400, "Select a supported OCR mode.")
        lang = self.headers.get("X-Atlas-Lang", "eng")
        if len(lang) > 100 or not re.fullmatch(r"[A-Za-z0-9_]+(?:\+[A-Za-z0-9_]+)*", lang):
            raise RequestError(400, "Use OCR language codes such as eng or chi_sim+eng.")
        pages = self.headers.get("X-Atlas-Pages", str(DEFAULT_PAGES))
        if not re.fullmatch(r"[0-9]{1,4}", pages) or not 1 <= int(pages) <= MAX_WEB_PAGES:
            raise RequestError(400, f"Choose a page limit between 1 and {MAX_WEB_PAGES}.")
        try:
            name = unquote(self.headers.get("X-Atlas-Name", "document.pdf"), errors="strict")
            password = unquote(self.headers.get("X-Atlas-Password", ""), errors="strict")
        except UnicodeError:
            raise RequestError(400, "The file name or password is incorrectly encoded.") from None
        name = name.replace("\\", "/").split("/")[-1]
        name = "".join(c for c in name if c.isprintable())[:180] or "document.pdf"
        if len(password) > 256:
            raise RequestError(400, "The PDF password exceeds 256 characters.")
        return dict(display_name=name, ocr=mode, ocr_lang=lang, max_pages=int(pages), password=password or None)

    def process(self, size, options, report_language):
        from .pipeline import analyze_pdf, numbers_csv
        from .report import render_report

        with tempfile.TemporaryDirectory(prefix="pdf-atlas-") as tmp:
            path = Path(tmp) / "input.pdf"
            with path.open("wb") as out:
                remaining = size
                while remaining:
                    part = self.rfile.read(min(64 * 1024, remaining))
                    if not part:
                        raise RequestError(400, "The upload ended before the full file arrived.")
                    out.write(part)
                    remaining -= len(part)
            try:
                evidence = analyze_pdf(path, **options)
                return {"html": render_report(evidence, language=report_language),
                        "evidence": evidence, "csv": numbers_csv(evidence)}
            except ValueError as error:
                message = str(error).replace(str(path), options["display_name"]).replace(tmp, "[local]")
                raise RequestError(422, message[:500] or "Could not read this PDF.") from None
            except Exception:
                raise RequestError(422, "Could not analyze the PDF. Check its password and file format, or run the CLI for diagnostics.") from None


def serve(port=8765, *, open_browser=False):
    """Start the local web interface and block until Ctrl+C."""
    with LocalServer(port) as server:
        url = f"http://127.0.0.1:{server.server_port}/"
        print(f"PDF Atlas: open {url} (Ctrl+C to stop).", flush=True)
        if open_browser:
            import webbrowser

            def open_tab():
                try:
                    webbrowser.open(url, new=2)
                except (OSError, webbrowser.Error):
                    print("Open the URL above in a local browser.", flush=True)

            threading.Thread(target=open_tab, daemon=True).start()
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
