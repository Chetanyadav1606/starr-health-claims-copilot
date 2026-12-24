"""A private copy of the app with made-up claims and a stand-in core system, for screenshots and the video.
Usage: python scripts/demo_site.py [port]     Then: cd frontend && node record-demo.mjs http://localhost:PORT
Everything goes to a temporary folder. The people, hospitals and bills do not exist, and nothing reaches the real core."""
import json, os, random, re, sys, tempfile, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT, PORT = Path(__file__).resolve().parents[1], int(sys.argv[1]) if len(sys.argv) > 1 else 8020
TMP = Path(tempfile.mkdtemp(prefix="starr-demo-"))
NS = "http://starrhealth.example/core/v1"
# policy: plan, member, age, sex, born, sum insured, first policy start
MEMBERS = {"DEMO1001": ("SMART", "Asha Sample", 34, "F", "1992-03-14", 500000, "2023-01-10"), "DEMO1002": ("FAMILY", "Rohan Demo", 41, "M", "1985-06-02", 500000, "2022-05-01"),
           "DEMO1003": ("FAMILY", "Kavya Test", 38, "F", "1988-02-20", 500000, "2022-08-15"), "DEMO1004": ("SMART", "Arjun Sample", 29, "M", "1997-01-09", 300000, "2024-02-01"),
           "DEMO1005": ("SMART", "Meera Demo", 45, "F", "1981-04-25", 500000, "2021-11-20"), "DEMO1006": ("SENIOR", "Dev Test", 67, "M", "1959-03-30", 500000, "2020-07-01"),
           "DEMO1007": ("FAMILY", "Nila Sample", 52, "F", "1974-05-05", 500000, "2023-03-03")}
A, B, C = "Example Demo Hospital", "Sample Care Clinic", "Test Eye Centre"
# id, policy, hospital, admitted, discharged, diagnosis, procedure, room text, items, changes
CLAIMS = [
    ("DEMO-001", "DEMO1002", B, "2026-11-03", "2026-11-06", "Typhoid fever (A01.0)", "Medical management", "Single room @ Rs 4,000/day x 3", [("Room rent", 12000), ("Nursing charges", 4500), ("Pharmacy", 9800), ("Diagnostics", 6400)], {}),
    ("DEMO-002", "DEMO1001", A, "2026-11-08", "2026-11-12", "Dengue fever (A90)", "Medical management", "Single room @ Rs 8,000/day x 4", [("Room rent", 32000), ("Nursing charges", 6000), ("Doctor visit charges", 10000), ("Pharmacy", 14200), ("Diagnostics", 8600), ("Gloves", 1200)], {}),
    ("DEMO-003", "DEMO1003", B, "2026-11-03", "2026-11-06", "Typhoid fever (A01.0)", "Medical management", "Single room @ Rs 4,000/day x 3", [("Room rent", 12000), ("Nursing charges", 4500), ("Pharmacy", 9800), ("Diagnostics", 6400)], {"bill_no": "DEMO/2026/1001"}),
    ("DEMO-004", "DEMO1004", A, "2026-11-10", "2026-11-13", "Dengue fever (A90)", "Medical management", "Single room @ Rs 3,000/day x 3", [("Room rent", 9000), ("Nursing charges", 3000), ("Pharmacy", 7700), ("Diagnostics", 5200)], {"total": 44900}),
    ("DEMO-005", "DEMO1005", B, "2026-11-19", "2026-11-14", "Pneumonia (J18.9)", "Medical management", "Single room @ Rs 5,000/day x 5", [("Room rent", 25000), ("Nursing charges", 7500), ("Pharmacy", 16300), ("Diagnostics", 9100)], {}),
    ("DEMO-006", "DEMO1006", C, "2026-11-15", "2026-11-16", "Cataract (H25.9)", "Phacoemulsification", "Single room @ Rs 4,000/day x 1", [("Room rent", 4000), ("Surgeon charges", 28000), ("OT charges", 14000), ("Pharmacy", 5200)], {}),
    ("DEMO-007", "DEMO1007", A, "2026-11-17", "2026-11-20", "Pneumonia (J18.9)", "Medical management", "Single room @ Rs 4,500/day x 3", [("Room rent", 13500), ("Nursing charges", 4200), ("Pharmacy", 11900), ("Diagnostics", 7300)], {"name": "Nitin Other", "age": 25, "sex": "M"}),
]

# Not loaded: the video uploads this one by hand
BY_HAND = ("DEMO-008", "DEMO1003", A, "2026-11-20", "2026-11-23", "Pneumonia (J18.9)", "Medical management", "Single room @ Rs 7,500/day x 3", [("Room rent", 22500), ("Nursing charges", 6000), ("Doctor visit charges", 9000), ("Pharmacy", 15400), ("Diagnostics", 8100), ("Gloves", 900)], {})


class Core(BaseHTTPRequestHandler):
    """Answers the four operations of the sandbox with the same field names."""
    sent: dict = {}

    def do_POST(self):
        x = self.rfile.read(int(self.headers["Content-Length"])).decode()
        op, g = re.search(r"Body><v1:(\w+)", x)[1], lambda k: (re.search(rf"<v1:{k}>([^<]*)<", x) or ["", ""])[1]
        time.sleep(random.uniform(.5, 1.1))
        if op == "Login":
            out = {"SessionToken": "demo", "ExpiresInSeconds": 300}
        elif op == "GetPolicy":
            p, n, age, sex, born, si, start = MEMBERS[g("PolicyNumber")]
            out = {"PolicyNumber": g("PolicyNumber"), "Plan": p, "MemberName": n, "Age": age, "Gender": sex, "DateOfBirth": born, "SumInsured": si, "FirstPolicyStartDate": start}
        elif op == "SubmitClaimDecision":
            out = self.sent.setdefault(g("ClaimId"), {"ReferenceNumber": f"DEMO-REF-{len(self.sent) + 1:03}", "Status": "ACCEPTED", "PayableAmount": g("PayableAmount")})
        else:
            out = self.sent[g("ClaimId")]
        b = f'<e:Envelope xmlns:e="http://schemas.xmlsoap.org/soap/envelope/"><e:Body><r xmlns="{NS}">{"".join(f"<{k}>{v}</{k}>" for k, v in out.items())}</r></e:Body></e:Envelope>'.encode()
        self.send_response(200); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

    def log_message(self, *a): pass


core = ThreadingHTTPServer(("127.0.0.1", 0), Core); threading.Thread(target=core.serve_forever, daemon=True).start()
os.environ.update({"STARR_ENV": "development", "STARR_DATABASE_URL": f"sqlite:///{(TMP / 'demo.db').as_posix()}", "STARR_DATA_DIR": str(TMP), "STARR_SOAP_URL": f"http://127.0.0.1:{core.server_port}",
                   "STARR_SOAP_USERNAME": "demo", "STARR_SOAP_PASSWORD": "demo", "STARR_SECRET_KEY": "demo", "STARR_BOOTSTRAP_USERS": "officer:officer-demo:officer", "STARR_DEMO_LOGIN": "demo:starr-demo-2026", "STARR_LLM_BASE_URL": ""})
sys.path.insert(0, str(ROOT / "backend"))
import pymupdf, uvicorn  # noqa: E401, E402
from app.core.db import SessionLocal  # noqa: E402
from app.main import app, migrate  # noqa: E402
from app.models import Claim, now  # noqa: E402
from app.services import audit  # noqa: E402
from app.workers.pipeline import attach  # noqa: E402
from app.workers.queue import enqueue  # noqa: E402


def sheet(title, sub, rows, items=(), total=None, card=False) -> bytes:
    """One printed page, turned slightly and saved as a picture so that it really has to be read."""
    d = pymupdf.open(); p = d.new_page(width=520 if card else 595, height=300 if card else 700); y = 50
    if card:
        p.draw_rect((0, 0, 520, 62), fill=(.12, .3, .6), color=None)
    p.insert_text((42, y - (10 if card else 0)), title, fontsize=19, fontname="hebo", color=(1, 1, 1) if card else (.08, .13, .23)); y += 34
    if sub:
        p.insert_text((42, y), sub, fontsize=13, fontname="hebo"); y += 28
    for k, v in rows:
        p.insert_text((42, y), k, fontsize=11); p.insert_text((215, y), str(v), fontsize=11.5, fontname="hebo" if card else "helv"); y += 23
    if items:
        y += 12
        for i, (k, v) in enumerate([("Particulars", "Amount (Rs)"), *[(k, f"{v:,.2f}") for k, v in items], ("TOTAL", f"{total:,.2f}")]):
            f = "hebo" if i == 0 or k == "TOTAL" else "helv"
            p.insert_text((42, y), k, fontsize=11.5, fontname=f); p.insert_text((420, y), v, fontsize=11.5, fontname=f); p.draw_line((42, y + 7), (545, y + 7), color=(.8, .84, .9)); y += 24
    if not card:
        p.insert_text((42, 660), "MADE-UP DOCUMENT FOR A DEMONSTRATION", fontsize=9, color=(.6, .2, .25))
    pix = p.get_pixmap(dpi=150, colorspace=pymupdf.csRGB)
    return pix.tobytes("jpg", jpg_quality=88)


def documents(i, c):
    cid, pol, hosp, adm, dis, diag, proc, room, items, ch = c
    plan, name, age, sex, born, si, _ = MEMBERS[pol]; n, a, s = ch.get("name", name), ch.get("age", age), ch.get("sex", sex)
    yield "bill.jpg", sheet(hosp, "FINAL BILL / INVOICE", [("GSTIN", "27AAAAA0000A1Z5"), ("Bill No:", ch.get("bill_no", f"DEMO/2026/{1000 + i}")), ("Bill Date:", dis), ("Patient:", n), ("Age / Sex:", f"{a} / {s}"), ("Admitted:", adm), ("Discharged:", dis), ("Room:", room)], items, ch.get("total", sum(v for _, v in items)))
    yield "discharge_summary.jpg", sheet(hosp, "DISCHARGE SUMMARY", [("Name:", n), ("Age:", f"{a} years"), ("Sex:", s), ("IP No:", f"IP{770100 + i}"), ("Date of admission:", adm), ("Date of discharge:", dis), ("Diagnosis:", diag), ("Procedure:", proc), ("Treating doctor:", "Dr. Example"), ("Course in hospital:", "Recovered well.")])
    yield "member_id.jpg", sheet("STARR HEALTH INSURANCE", "", [("Member:", name), ("Policy No:", pol), ("Plan:", {"SMART": "Smart Health", "FAMILY": "Family Floater", "SENIOR": "Senior Care"}[plan]), ("DOB:", born), ("Sum insured:", f"Rs {si:,}")], card=True)


if __name__ == "__main__":
    migrate()
    folder = TMP / "upload"; folder.mkdir()
    for n, b in documents(8, BY_HAND):
        (folder / n).write_bytes(b)
    for i, c in enumerate(CLAIMS, 1):
        files = list(documents(i, c))
        with SessionLocal() as s:
            s.add(Claim(id=c[0], policy_number=c[1], source="upload", received_at=now())); s.commit()
        attach(c[0], files); audit.record("claim_created", claim_id=c[0], new={"via": "demo"}); enqueue(c[0])
        time.sleep(.01)
    (ROOT / "data" / "demo-upload.txt").write_text(str(folder))
    uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="warning")
