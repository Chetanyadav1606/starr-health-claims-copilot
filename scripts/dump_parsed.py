"""Developer tool: print what the parser reads from the OCR cache. Usage: python scripts/dump_parsed.py [CLM001,...]"""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT / "backend"))
from app.services.extraction.ocr import PageOCR
from app.services.extraction.parse import parse_document
only = sys.argv[1].split(",") if len(sys.argv) > 1 else None
for f in sorted((ROOT / "data/ocr_cache").glob("*.json")):
    c, n = f.stem.split("__")
    if only and c not in only: continue
    d = parse_document([PageOCR.from_dict(x) for x in json.loads(f.read_text())])
    v = {k: str(x.value) for k, x in d.fields.items() if k not in ("treating_doctor","hospital","gender","icd_code","bill_date","plan","sum_insured")}
    s = sum(i["amount"] for i in d.line_items)
    items = " ".join(f"{i['name']}={int(i['amount'])}" + ("" if i["category"] != "unknown" else "??") for i in d.line_items)
    print(c, n, d.doc_type[:9], d.type_confidence, d.subtype or "", v, items, f"SUM={s}" if s else "", "UNPARSED" + str(d.unparsed_rows) if d.unparsed_rows else "")
