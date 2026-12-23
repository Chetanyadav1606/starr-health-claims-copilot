"""Developer tool: OCR the whole dataset once into data/ocr_cache so parser work does not wait for OCR.
Usage: python scripts/ocr_cache.py [workers] [CLM001,CLM002]"""
import json, sys, time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
OUT = ROOT / "data" / "ocr_cache"

def run(p):
    from app.services.extraction.ocr import ocr_file
    t = time.time()
    r = ocr_file(p)
    (OUT / f"{p.parent.name}__{p.name}.json").write_text(json.dumps([x.to_dict() for x in r]))
    return p.parent.name + "/" + p.name, round(time.time() - t, 1), sum(len(x.lines) for x in r)

if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    workers = int(sys.argv[1]) if len(sys.argv) > 1 else 3
    only = sys.argv[2].split(",") if len(sys.argv) > 2 else None
    todo = [p for p in sorted((ROOT / "dataset/claims").glob("CLM*/*"))
            if (not only or p.parent.name in only) and not (OUT / f"{p.parent.name}__{p.name}.json").exists()]
    t = time.time()
    with ProcessPoolExecutor(workers) as ex:
        for r in ex.map(run, todo):
            print(*r, flush=True)
    print("total", round(time.time() - t, 1), "s for", len(todo))
