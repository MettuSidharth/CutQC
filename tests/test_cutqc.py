import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from cutqc import BASE, analyze, classify, intersect, subtract, segment, paired, command, validate_intent
from benchmark import score,run
from server import create_server

class IntervalTests(unittest.TestCase):
    def test_intersection(self):
        self.assertEqual(intersect([(1,4)],[(2,3),(5,6)]),[(2,3)])
    def test_subtract_partial(self):
        self.assertEqual(subtract([(1,7)],[(2,4),(5,6)]),[(1,2),(4,5),(6,7)])
    def test_declared_only_removes_overlap(self):
        flags, skipped=classify([segment("black",1,4)],intent=[segment("black",1,2)])
        self.assertEqual(flags,[segment("black",2,4)])
        self.assertEqual(skipped[0]["reason"],"Declared editorial intent")
    def test_kind_isolation(self):
        flags,_=classify([segment("black",1,4)],intent=[segment("freeze",1,4)])
        self.assertEqual(len(flags),1)
    def test_invalid_metadata(self):
        for bad in (None, {}, [{"kind":"unknown","start":0,"end":1}],
                    [{"kind":"black","start":float("nan"),"end":1}],
                    [{"kind":"black","start":2,"end":1}],
                    [{"kind":"black","start":0,"end":9}],
                    [{"kind":"black","start":True,"end":2}]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                validate_intent(bad,8)
    def test_short_fault_tradeoff(self):
        raw=[segment("black",1,1.32)]
        self.assertEqual(classify(raw,"baseline")[0],raw)
        self.assertEqual(classify(raw)[0],[])
    def test_open_ended_detectors(self):
        self.assertEqual(paired("silence_start: 7", "silence_start","silence_end",8),[(7,8)])
    def test_one_to_one_matching(self):
        r=score([segment("black",1,3)],[segment("black",1,3),segment("black",1,3)])
        self.assertEqual((r["tp"],r["fp"],r["fn"]),(1,1,0))

class MediaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result=run()
        cls.clips={x["id"]:x for x in cls.result["clips"]}
    def test_benchmark(self):
        b,a=self.result["policies"]["baseline"],self.result["policies"]["aware"]
        self.assertEqual((b["tp"],b["fp"],b["fn"]),(13,10,0))
        self.assertEqual((a["tp"],a["fp"],a["fn"]),(11,1,2))
        self.assertGreater(a["precision"],b["precision"])
    def test_clean_and_trailing(self):
        self.assertFalse(self.clips["clean"]["aware"])
        self.assertEqual(self.clips["trailing"]["aware"][-1]["end"],8)
    def test_channel_partition(self):
        self.assertEqual({x["kind"] for x in self.clips["audio_dropout"]["aware"]},{"silence","left_dropout","right_dropout"})
    def test_declared_intent_toggle(self):
        c=self.clips["editorial"]
        self.assertFalse(c["aware"])
        self.assertGreater(len(analyze(BASE/"fixtures"/c["filename"])["aware"]),0)
    def test_no_audio_warns(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"silent.mp4"
            command(["-v","error","-f","lavfi","-i","testsrc2=size=160x90:rate=25:d=1","-an","-c:v","libx264",str(p)])
            self.assertTrue(analyze(p)["warnings"])

class HTTPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server=create_server(0);cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True);cls.thread.start()
        cls.url=f"http://127.0.0.1:{cls.server.server_port}"
    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown();cls.server.server_close();cls.thread.join()
    def test_page_and_analysis(self):
        with urlopen(self.url) as r: self.assertIn(b"CutQC",r.read())
        with urlopen(self.url+"/api/analyze?id=export_faults") as r:
            self.assertEqual(len(json.load(r)["aware"]),3)
    def test_range_seeking(self):
        with urlopen(Request(self.url+"/media/clean.mp4",headers={"Range":"bytes=10-19"})) as r:
            self.assertEqual(r.status,206);self.assertEqual(len(r.read()),10)
            self.assertTrue(r.headers["Content-Range"].startswith("bytes 10-19/"))
    def test_no_arbitrary_path_or_external_origin(self):
        for req in [self.url+"/media/../server.py",Request(self.url+"/api/regenerate",method="POST",headers={"Origin":"https://example.com"})]:
            with self.assertRaises(HTTPError):urlopen(req)
    def test_benchmark_endpoint(self):
        with urlopen(self.url+"/api/benchmark") as r:self.assertEqual(json.load(r)["policies"]["aware"]["tp"],11)

if __name__=="__main__":unittest.main()
