"""Generate six entirely fictional clips with predeclared ground truth."""
import json
from pathlib import Path
from cutqc import BASE, command, segment

def seg(kind,s,e): return segment(kind,s,e)
# Each clip 8 seconds. Ground truth describes a QC policy: very brief editorial cuts are
# tolerated; intentional still/black require declarations; all other inserted events are defects.
SPECS = [
    dict(id="clean", title="Clean export", black=[], freeze=[], left=[], right=[], truth=[], intent=[]),
    dict(id="export_faults", title="Interrupted render", black=[(2,3.4)], freeze=[(5,6.5)], left=[(3.6,4.6)], right=[(3.6,4.6)],
         truth=[seg("black",2,3.4),seg("freeze",5,6.5),seg("silence",3.6,4.6)], intent=[]),
    dict(id="audio_dropout",title="Audio-channel failure",black=[],freeze=[],left=[(1,2.5),(5.2,6.5)],right=[(3,4.2),(5.2,6.5)],
         truth=[seg("left_dropout",1,2.5),seg("right_dropout",3,4.2),seg("silence",5.2,6.5)],intent=[]),
    dict(id="editorial",title="Intentional title and fade",black=[(0,1),(4,4.3)],freeze=[(2,3.4)],left=[(0,1),(4,4.3)],right=[(0,1),(4,4.3)],
         truth=[],intent=[seg("black",0,1),seg("silence",0,1),seg("freeze",2,3.4)]),
    dict(id="mixed",title="Mixed creative and export faults",black=[(0,0.8),(3,4.2)],freeze=[(1,1.3),(5,6.5)],left=[(0,.8),(2,2.3),(6.5,7.6)],right=[(0,.8),(2,2.3)],
         truth=[seg("black",3,4.2),seg("freeze",5,6.5),seg("left_dropout",6.5,7.6)],
         intent=[seg("black",0,.8),seg("silence",0,.8)]),
    dict(id="brief_fault",title="Brief but unacceptable glitch",black=[(3,3.32)],freeze=[],left=[(3,3.32)],right=[(3,3.32)],
         truth=[seg("black",3,3.32),seg("silence",3,3.32)],intent=[]),
    dict(id="unknown_intent",title="Undeclared intentional still",black=[],freeze=[(2,3.8)],left=[],right=[],truth=[],intent=[]),
    dict(id="trailing",title="End-of-export interruption",black=[],freeze=[(6.2,8)],left=[(6.6,8)],right=[(6.6,8)],
         truth=[seg("freeze",6.2,8),seg("silence",6.6,8)],intent=[]),
]
def expr(intervals):
    return "+".join(f"gte(t,{s})*lt(t,{e})" for s,e in intervals) or "0"

def generate(directory=BASE/"fixtures"):
    directory.mkdir(parents=True,exist_ok=True)
    for spec in SPECS:
        name=directory/(spec["id"]+".mp4")
        video="testsrc2=size=480x270:rate=25:duration=8"
        # A static patterned card approximates a stalled render. Switching to static
        # rather than repeating one prior frame intentionally isolates the detector.
        filters=[]
        if spec["freeze"]:
            filters.append(f"drawbox=x=0:y=0:w=iw:h=ih:color=0x38586e:t=fill:enable='{expr(spec['freeze'])}'")
        if spec["black"]:
            filters.append(f"drawbox=x=0:y=0:w=iw:h=ih:color=black:t=fill:enable='{expr(spec['black'])}'")
        audio=f"aevalsrc='0.12*sin(2*PI*440*t)*(1-({expr(spec['left'])}))|0.12*sin(2*PI*660*t)*(1-({expr(spec['right'])}))':s=48000:d=8"
        args=["-v","error","-y","-f","lavfi","-i",video,"-f","lavfi","-i",audio]
        if spec["id"] == "editorial":
            filters.append("fade=t=in:st=1:d=0.4")
        if filters: args+=["-vf",",".join(filters)]
        args+=["-c:v","libx264","-pix_fmt","yuv420p","-preset","fast","-crf","18","-c:a","aac","-b:a","128k","-movflags","+faststart","-t","8",str(name)]
        command(args)
    manifest=[{**{k:s[k] for k in ("id","title","truth","intent")},"filename":s["id"]+".mp4"} for s in SPECS]
    (directory/"manifest.json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")
    return manifest
if __name__=="__main__":
    generate()
    print("Generated 8 fictional eight-second MP4 files and ground truth.")
