"""Local Windows Media Foundation CutQC review lab.

Explicit alternate entry point; original FFmpeg CLI, server and benchmark untouched.
"""
import argparse
import json
from urllib.parse import urlsplit, parse_qs
from http.server import ThreadingHTTPServer
from cutqc import BASE
from server import Handler, LOCK, FIX
from cutqc_windows import BACKEND, analyze_windows, run_windows_benchmark


def clips():
    return json.loads((FIX/"manifest.json").read_text(encoding="utf-8"))


def page():
    text=(BASE/"index.html").read_text(encoding="utf-8")
    text=text.replace('Post-production / local analysis lab','Windows native / live analysis lab')
    text=text.replace("All analysis is performed locally by FFmpeg.", "All analysis is performed locally by Windows Media Foundation.")
    text=text.replace("FFmpeg scan complete.", "Windows-native scan complete.")
    text=text.replace("FFmpeg signal processing", "Windows Media Foundation signal processing")
    text=text.replace('<button id="regenerate" class="pill">Regenerate synthetic fixtures</button>',
        '<button id="regenerate" class="pill" disabled title="Fixture regeneration requires the original FFmpeg backend.">Fixture generation unavailable here</button>')
    text=text.replace("Eight generated clips, 64 seconds.", "Eight unchanged synthetic clips, 64 seconds; native benchmark computed at server startup.")
    return text.encode("utf-8")


class WindowsHandler(Handler):
    def do_GET(self):
        if not self.get_allowed():
            self.send_error(403)
            return
        url=urlsplit(self.path)
        if url.path=="/":
            data=page()
            self.send_response(200)
            self.send_header("Content-Type","text/html; charset=utf-8")
            self.send_header("Content-Length",str(len(data)))
            self.send_header("Cache-Control","no-store")
            self.end_headers()
            self.wfile.write(data)
            return
        if url.path=="/api/benchmark":
            self.send_json(self.server.windows_benchmark)
            return
        if url.path=="/api/analyze":
            query=parse_qs(url.query)
            clip=next((c for c in clips() if c["id"]==query.get("id",[""])[0]), None)
            if not clip:
                self.send_error(404)
                return
            try:
                with LOCK:
                    use_intent=query.get("intent",["yes"])[0]=="yes"
                    self.send_json({**clip,**analyze_windows(FIX/clip["filename"], clip["intent"] if use_intent else [])})
            except (ValueError,RuntimeError,OSError) as e:
                self.send_json({"error":str(e)},500)
            return
        # Only allow listed fixture media and clip catalog.
        if url.path=="/api/clips":
            self.send_json(clips())
            return
        entry=next((c for c in clips() if url.path=="/media/"+c["id"]+".mp4"), None)
        if entry:
            self.serve_media(FIX/entry["filename"])
            return
        self.send_error(404)

    def do_POST(self):
        if not self.get_allowed() or self.headers.get("Origin")!=f"http://127.0.0.1:{self.server.server_port}":
            self.send_error(403)
            return
        self.send_json({"error":"This native backend does not regenerate fixtures."},501)


def create_windows_server(port=8793, benchmark=None):
    # Benchmark is performed using actual Windows-native decoding, not historical FFmpeg data.
    data=run_windows_benchmark() if benchmark is None else benchmark
    s=ThreadingHTTPServer(("127.0.0.1",port), WindowsHandler)
    s.windows_benchmark=data
    return s


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--port",type=int,default=8793)
    args=parser.parse_args()
    print("Computing native benchmark from eight existing fixtures...",flush=True)
    with create_windows_server(args.port) as server:
        print(f"{BACKEND}: http://127.0.0.1:{server.server_port}/",flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
