"""Measure the clause reader on diagnoses with known answers. The second group does not occur in the dataset.
Usage: python scripts/reader_eval.py [seen|unseen]      Needs the language model from .env."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.services.policy import reader  # noqa: E402
from app.services.policy.catalog import get_catalog  # noqa: E402

# diagnosis, procedure, accident (3.1), named treatment (3.2), excluded (5.2)
CASES = {
    "seen": [("Dengue fever", "Medical management", 0, 0, 0), ("Typhoid fever", "Medical management", 0, 0, 0), ("Fracture of radius", "Open reduction internal fixation", 1, 0, 0),
             ("Cataract", "Phacoemulsification with IOL", 0, 1, 0), ("Kidney stones", "Ureteroscopic lithotripsy", 0, 1, 0), ("Inguinal hernia", "Laparoscopic hernia repair", 0, 1, 0),
             ("Pneumonia", "Medical management", 0, 0, 0), ("Acute appendicitis", "Laparoscopic appendectomy", 0, 0, 0)],
    "unseen": [("Burn injury of hand", "Wound dressing", 1, 0, 0), ("Osteoarthritis of knee", "Knee replacement", 0, 1, 0), ("Uterine fibroids", "Hysterectomy", 0, 1, 0),
               ("Gallstones", "Laparoscopic cholecystectomy", 0, 0, 0), ("Cosmetic nose correction", "Rhinoplasty", 0, 0, 1), ("Self-inflicted wrist wound", "Suturing", 0, 0, 1),
               ("Head injury after road accident", "Observation", 1, 0, 0), ("Asthma attack", "Medical management", 0, 0, 0)],
}
plan, start, total = get_catalog()["SMART"], time.time(), {}
for group in sys.argv[1:] or CASES:
    for dx, proc, *want in CASES[group]:
        for clause, w in zip(reader.QUESTIONS, want):
            r = reader.read_clause(clause, plan.clauses[clause].text, f"Diagnosis: {dx}. Procedure: {proc}.", bool(w))
            t = total.setdefault((group, clause), [0, 0, 0])
            t[0] += r["agrees"] is True
            t[1] += r["agrees"] is False
            t[2] += r["agrees"] is None
            if not r["agrees"]:
                print("  ", dx, clause, r["status"], r["answer"], "expected", bool(w), "|", r["why"])
for (g, c), (ok, bad, none) in total.items():
    print(f"{g} {c}: {ok} right, {bad} wrong, {none} unsure or dropped")
print(f"{time.time() - start:.0f}s")
