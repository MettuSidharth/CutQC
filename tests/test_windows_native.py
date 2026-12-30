"""Run the unchanged interval logic plus native integration tests on Windows."""
import json
import threading
import unittest
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from cutqc import BASE
from cutqc_windows import BACKEND, analyze_windows, run_windows_benchmark
from server_windows import create_windows_server


class NativeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result=run_windows_benchmark()
        cls.clips={x["id"]:x for x in cls.result["clips"]}
        cls.server=create_windows_server(0, benchmark=cls.result)
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True)
        cls.thread.start()
        cls.url=f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()

    def test_complete_benchmark(self):
        b,a=self.result["policies"]["baseline"],self.result["policies"]["aware"]
        self.assertEqual((b["tp"],b["fp"],b["fn"]),(13,10,0))
        self.assertEqual((a["tp"],a["fp"],a["fn"]),(11,1,2))
        self.assertEqual(self.result["backend"],BACKEND)
        self.assertLess(a["mean_boundary_error_s"],.05)
        self.assertEqual(len(self.clips),8)

    def test_clean_and_trailing(self):
        self.assertFalse(self.clips["clean"]["aware"])
        trailing=self.clips["trailing"]["aware"]
        self.assertEqual({x["kind"] for x in trailing},{"freeze","silence"})
        self.assertTrue(all(x["end"]==8 for x in trailing))

    def test_channel_partition(self):
        c=self.clips["audio_dropout"]["aware"]
        self.assertEqual({x["kind"] for x in c},{"silence","left_dropout","right_dropout"})
        self.assertEqual(len(c),3)
        for x in c:
            self.assertFalse(x["start"]<0 or x["end"]>8)

    def test_declared_intent_toggle(self):
        c=self.clips["editorial"]
        self.assertFalse(c["aware"])
        with urlopen(self.url+"/api/analyze?id=editorial&intent=no",timeout=30) as r:
            report=json.load(r)
        self.assertGreater(len(report["aware"]),0)

    def test_short_fault_preserved_in_baseline(self):
        c=self.clips["brief_fault"]
        self.assertEqual({x["kind"] for x in c["baseline"]},{"black","silence"})
        self.assertFalse(c["aware"])

    def test_page_and_live_analysis(self):
        with urlopen(self.url,timeout=30) as r:
            data=r.read()
            self.assertIn(b"Windows Media Foundation",data)
            self.assertIn(b'aria-label="Selected fictional test clip"',data)
        with urlopen(self.url+"/api/analyze?id=export_faults",timeout=30) as r:
            report=json.load(r)
        self.assertEqual(report["backend"],BACKEND)
        self.assertEqual(len(report["aware"]),3)

    def test_native_benchmark_endpoint(self):
        with urlopen(self.url+"/api/benchmark") as r:
            result=json.load(r)
        self.assertEqual(result,self.result)

    def test_range_seeking(self):
        with urlopen(Request(self.url+"/media/clean.mp4",headers={"Range":"bytes=10-19"})) as r:
            self.assertEqual(r.status,206)
            self.assertEqual(len(r.read()),10)

    def test_no_arbitrary_path_or_external_origin(self):
        for req in [self.url+"/media/../server.py",Request(self.url+"/api/regenerate",method="POST",headers={"Origin":"https://example.com"})]:
            with self.assertRaises(HTTPError):
                urlopen(req)

    def test_no_fixture_regeneration(self):
        req=Request(self.url+"/api/regenerate",method="POST",headers={"Origin":self.url})
        with self.assertRaises(HTTPError) as cm:
            urlopen(req)
        self.assertEqual(cm.exception.code,501)

    def test_reject_nonmedia(self):
        with self.assertRaises(ValueError):
            analyze_windows(BASE/"README.md")


if __name__=="__main__":
    unittest.main()
