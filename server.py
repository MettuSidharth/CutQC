"""Loopback-only inspection lab for generated media. No uploads or remote URLs."""
import argparse
import json
import re
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit, parse_qs
from cutqc import BASE, analyze
from fixtures import generate
from benchmark import run

LOCK=threading.RLock()
FIX=BASE/"fixtures"

def manifest():
    if not (FIX/"manifest.json").is_file():
        generate()
    return json.loads((FIX/"manifest.json").read_text(encoding="utf-8"))

class Handler(SimpleHTTPRequestHandler):
    def log_message(self,*args): pass
    def send_json(self,data,status=200):
        body=json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type","application/json")
        self.send_header("Cache-Control","no-store")
        self.send_header("Content-Length",str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    def get_allowed(self):
        host=self.headers.get("Host","")
        return host==f"127.0.0.1:{self.server.server_port}"
    def do_GET(self):
        if not self.get_allowed():
            self.send_error(403);return
        url=urlsplit(self.path)
        try:
            with LOCK:
                clips=manifest()
                if url.path=="/":
                    data=(BASE/"index.html").read_bytes()
                    self.send_response(200);self.send_header("Content-Type","text/html; charset=utf-8")
                    self.send_header("Content-Length",str(len(data)));self.send_header("Cache-Control","no-store")
                    self.end_headers();self.wfile.write(data);return
                if url.path=="/api/clips":
                    self.send_json(clips);return
                if url.path=="/api/benchmark":
                    self.send_json(json.loads((BASE/"benchmark.json").read_text()) if (BASE/"benchmark.json").exists() else run())
                    return
                query=parse_qs(url.query)
                clip_id=query.get("id",[""])[0] if url.path=="/api/analyze" else url.path.removeprefix("/media/").removesuffix(".mp4")
                clip=next((c for c in clips if c["id"]==clip_id),None)
                if not clip: self.send_error(404);return
                if url.path=="/api/analyze":
                    use_intent=query.get("intent",["yes"])[0]=="yes"
                    self.send_json({**clip,**analyze(FIX/clip["filename"],clip["intent"] if use_intent else [])})
                    return
                if url.path==f"/media/{clip_id}.mp4":
                    self.serve_media(FIX/clip["filename"]);return
                self.send_error(404)
        except (ValueError,RuntimeError,OSError) as e:
            self.send_json({"error":str(e)},500)
    def serve_media(self,path):
        size=path.stat().st_size
        start,end=0,size-1
        range_header=self.headers.get("Range")
        if range_header:
            m=re.fullmatch(r"bytes=(\d*)-(\d*)",range_header)
            if not m or (not m[1] and not m[2]):
                self.send_error(416);return
            if not m[1]:
                start=max(0,size-int(m[2]))
            else:
                start=int(m[1]);end=min(end,int(m[2])) if m[2] else end
            if start>end or start>=size:
                self.send_response(416);self.send_header("Content-Range",f"bytes */{size}");self.end_headers();return
        self.send_response(206 if range_header else 200)
        self.send_header("Content-Type","video/mp4")
        self.send_header("Accept-Ranges","bytes")
        if range_header:self.send_header("Content-Range",f"bytes {start}-{end}/{size}")
        self.send_header("Content-Length",str(end-start+1));self.end_headers()
        with path.open("rb") as file:
            file.seek(start);remaining=end-start+1
            while remaining:
                chunk=file.read(min(65536,remaining))
                if not chunk:break
                try:self.wfile.write(chunk)
                except (BrokenPipeError,ConnectionResetError):break
                remaining-=len(chunk)
    def do_POST(self):
        if not self.get_allowed() or self.headers.get("Origin")!=f"http://127.0.0.1:{self.server.server_port}":
            self.send_error(403);return
        if self.path!="/api/regenerate": self.send_error(404);return
        try:
            with LOCK:
                clips=generate()
                results=run()
                (BASE/"benchmark.json").write_text(json.dumps(results,indent=2),encoding="utf-8")
                self.send_json({"clips":clips,"benchmark":results["policies"]})
        except (ValueError,RuntimeError,OSError) as e:
            self.send_json({"error":str(e)},500)

def create_server(port=8768):
    return ThreadingHTTPServer(("127.0.0.1",port),Handler)

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--port",type=int,default=8768)
    args=parser.parse_args()
    print(f"CutQC local lab: http://127.0.0.1:{args.port}/")
    with create_server(args.port) as server:
        try:server.serve_forever()
        except KeyboardInterrupt:pass
