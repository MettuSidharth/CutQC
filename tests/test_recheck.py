"""Independent real-media edge cases with predeclared synthetic truth."""
import tempfile,unittest
from pathlib import Path
from cutqc import analyze,command,segment
from benchmark import score
from fixtures import expr

class ExtendedMedia(unittest.TestCase):
    def test_short_video_tail_is_not_frozen(self):
        with tempfile.TemporaryDirectory() as root:
            p=Path(root)/"mismatch.mp4"
            command(["-v","error","-f","lavfi","-i","testsrc2=size=160x90:rate=25:d=3",
                "-f","lavfi","-i","sine=frequency=440:sample_rate=48000:d=6",
                "-vf","drawbox=x=0:y=0:w=iw:h=ih:color=0x38586e:t=fill:enable='gte(t,1.5)'",
                "-c:v","libx264","-pix_fmt","yuv420p","-c:a","aac",str(p)])
            report=analyze(p)
            self.assertEqual(report["metadata"]["duration"],6.0)
            self.assertEqual(report["metadata"]["video_end"],3.0)
            self.assertEqual(len(report["aware"]),1)
            self.assertEqual(report["aware"][0]["kind"],"freeze")
            self.assertAlmostEqual(report["aware"][0]["end"],3.0,delta=.05)
            self.assertTrue(any("Video ends at" in x for x in report["warnings"]))
    def test_short_audio_tail_not_total_silence(self):
        with tempfile.TemporaryDirectory() as root:
            p=Path(root)/"audio_mismatch.mp4"
            command(["-v","error","-f","lavfi","-i","testsrc2=size=160x90:rate=25:d=6",
                "-f","lavfi","-i","aevalsrc='0.12*sin(2*PI*440*t)*(lt(t,1.5))':s=48000:d=3",
                "-c:v","libx264","-pix_fmt","yuv420p","-c:a","aac",str(p)])
            report=analyze(p)
            self.assertEqual(report["metadata"]["audio_end"],3)
            silence=[x for x in report["aware"] if x["kind"]=="silence"]
            self.assertEqual(len(silence),1)
            self.assertAlmostEqual(silence[0]["end"],3.0,delta=.05)
            self.assertTrue(any("Audio ends at" in x for x in report["warnings"]))
    def test_terminal_black(self):
        with tempfile.TemporaryDirectory() as root:
            p=Path(root)/"end_black.mp4"
            command(["-v","error","-f","lavfi","-i","testsrc2=size=160x90:rate=25:d=4",
                "-f","lavfi","-i","sine=frequency=440:sample_rate=48000:d=4",
                "-vf","drawbox=x=0:y=0:w=iw:h=ih:color=black:t=fill:enable='gte(t,2)'",
                "-c:v","libx264","-pix_fmt","yuv420p","-c:a","aac",str(p)])
            report=analyze(p)
            self.assertEqual(len(report["aware"]),1)
            self.assertEqual(report["aware"][0]["kind"],"black")
            self.assertAlmostEqual(report["aware"][0]["end"],4.0,delta=.05)
    def test_long_stereo_reel(self):
        # 48s (1,200 frames / 2,304,000 samples per channel at 48 kHz).
        duration=48
        black=[(2,3.2),(13,14.2),(25,26.2),(44,45.2)]
        freeze=[(5,6.4),(18,19.6),(31,32.6),(46,48)]
        left=[(8,9.2),(16,17.2),(23,24.4),(35,36.3),(40,41.4)]
        right=[(10,11.4),(16,17.2),(27,28.4),(40,41.4)]
        truth=[segment("black",s,e) for s,e in black]+[segment("freeze",s,e) for s,e in freeze]
        truth += [segment("left_dropout",s,e) for s,e in [(8,9.2),(23,24.4),(35,36.3)]]
        truth += [segment("right_dropout",s,e) for s,e in [(10,11.4),(27,28.4)]]
        truth += [segment("silence",s,e) for s,e in [(16,17.2),(40,41.4)]]
        self.assertEqual(len(truth),15)
        with tempfile.TemporaryDirectory() as root:
            p=Path(root)/"long.mp4"
            video=f"testsrc2=size=160x90:rate=25:d={duration}"
            audio=f"aevalsrc='0.12*sin(2*PI*440*t)*(1-({expr(left)}))|0.12*sin(2*PI*660*t)*(1-({expr(right)}))':s=48000:d={duration}"
            vf=f"drawbox=x=0:y=0:w=iw:h=ih:color=0x38586e:t=fill:enable='{expr(freeze)}',drawbox=x=0:y=0:w=iw:h=ih:color=black:t=fill:enable='{expr(black)}'"
            command(["-v","error","-f","lavfi","-i",video,"-f","lavfi","-i",audio,"-vf",vf,"-c:v","libx264","-pix_fmt","yuv420p","-preset","fast","-c:a","aac",str(p)])
            report=analyze(p)
            for mode in ("baseline","aware"):
                metrics=score(truth,report[mode])
                self.assertEqual((metrics["tp"],metrics["fp"],metrics["fn"]),(15,0,0),str(report[mode]))
            # Existing user control: declaring one black and one silence interval
            # suppresses those specific flags, not all events of either type.
            revised=analyze(p,[segment("black",2,3.2),segment("silence",40,41.4)])
            self.assertEqual(len(revised["aware"]),13)
            self.assertEqual(len(revised["baseline"]),15)
if __name__=="__main__":unittest.main()
