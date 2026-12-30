"""Compare policies on independently declared fixture intervals."""
import json
from pathlib import Path
from cutqc import BASE, KINDS, analyze
from fixtures import generate

def score(truth, predictions):
    """Maximum-cardinality one-to-one matches by kind and >=0.5 temporal IoU."""
    edges = {}
    for i,t in enumerate(truth):
        choices=[]
        for j,p in enumerate(predictions):
            if p["kind"] != t["kind"]:
                continue
            overlap=max(0,min(t["end"],p["end"])-max(t["start"],p["start"]))
            union=max(t["end"],p["end"])-min(t["start"],p["start"])
            if union>0 and overlap/union>=.5: choices.append((overlap/union,j))
        edges[i]=[j for _,j in sorted(choices,reverse=True)]
    matched={}
    def augment(i,visited):
        for j in edges[i]:
            if j in visited: continue
            visited.add(j)
            if j not in matched or augment(matched[j],visited):
                matched[j]=i
                return True
        return False
    for i in edges: augment(i,set())
    errors=[abs(truth[i][k]-predictions[j][k]) for j,i in matched.items() for k in ("start","end")]
    return {"tp":len(matched),"fp":len(predictions)-len(matched),"fn":len(truth)-len(matched),"timing_errors":errors}

def aggregate(rows):
    tp,fp,fn=(sum(r[k] for r in rows) for k in ("tp","fp","fn"))
    errors=[e for r in rows for e in r["timing_errors"]]
    p=tp/(tp+fp) if tp+fp else 0
    r=tp/(tp+fn) if tp+fn else 0
    return {"tp":tp,"fp":fp,"fn":fn,"precision":round(p,4),"recall":round(r,4),
            "f1":round(2*p*r/(p+r),4) if p+r else 0,
            "mean_boundary_error_s":round(sum(errors)/len(errors),4) if errors else None}

def run(directory=BASE/"fixtures"):
    manifest=json.loads((directory/"manifest.json").read_text()) if (directory/"manifest.json").exists() else generate(directory)
    rows=[]
    for clip in manifest:
        report=analyze(directory/clip["filename"],clip["intent"])
        rows.append({**clip,**report,"scores":{mode:score(clip["truth"],report[mode]) for mode in ("baseline","aware")}})
    return {"dataset":"Eight synthetic, 8-second fixture clips; 64 seconds total.",
            "match":"Same kind, temporal IoU >= 0.5, one-to-one maximum cardinality.",
            "policies":{mode:aggregate([x["scores"][mode] for x in rows]) for mode in ("baseline","aware")},
            "clips":rows}
if __name__=="__main__":
    result=run()
    (BASE/"benchmark.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
    print(json.dumps(result["policies"],indent=2))
