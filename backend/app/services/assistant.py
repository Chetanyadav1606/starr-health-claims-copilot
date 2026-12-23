"""Grounded claim assistant. It retrieves facts the system already recorded and explains them.

Answers are assembled from numbered sources (calculation steps, clauses, document pages). A model, if configured, may
only rephrase them; anything it adds that is not in the sources causes its text to be thrown away.
"""
import re

from ..core.config import get_settings
from ..models import Claim
from . import llm
from .adjudication.engine import inr
from .policy.catalog import get_catalog, search_clauses
from .policy.interpret import interpretations

TOPICS = [
    ("compare", r"\bcompar|\bversus\b|\bvs\b"), ("missing", r"missing|incomplete|which documents|what documents"),
    ("fraud", r"flag|fraud|suspicious|duplicate|mismatch|tamper|inconsisten"),
    ("decision", r"why .*(reject|quer|approv|partial)|recommend|decision"),
    ("deduction", r"deduct|reduc|cut|not paid|less|co-?pay|room|non.?payable|sub.?limit|proportion"),
    ("calculation", r"calculat|payable|how much|amount|work(ed)? out|total"),
    ("clause", r"clause|policy|wording|cover|waiting|exclu"),
    ("facts", r"who|patient|hospital|diagnos|admi|discharg|age|when|bill number|medicine|prescri"),
]
SUGGESTIONS = ["How was the payable amount calculated?", "Why was this amount deducted?", "Which policy clauses apply?",
               "Why is this claim flagged?", "What documents are missing?"]


class Sources:
    def __init__(self):
        self.items = []

    def doc(self, f: dict, label: str) -> str:
        return self._add({"kind": "document", "label": f"{label}: {f['document']} p.{f['page']}", "document_id": f["document_id"], "page": f["page"], "box": f["box"]})

    def clause(self, plan, clause: str) -> str:
        c = plan.cite(clause)
        return self._add({"kind": "policy", "label": f"Clause {clause}, {c['document']} p.{c['page']}", "clause": clause, "plan": plan.plan, "text": c["text"], "page": c["page"]})

    def calc(self, label: str) -> str:
        return self._add({"kind": "calculation", "label": label})

    def _add(self, it):
        for i, x in enumerate(self.items):
            if x["label"] == it["label"]:
                return f"[{i + 1}]"
        self.items.append(it)
        return f"[{len(self.items)}]"


def answer(claim: Claim, question: str, other: Claim | None = None) -> dict:
    q = question.lower()
    x, adj, member = claim.extraction, claim.adjudication, claim.policy_snapshot
    plan, s, src = get_catalog()[member["plan"]], adj["summary"], Sources()
    topic = next((t for t, rx in TOPICS if re.search(rx, q)), None)
    fields, out, unsure = x["fields"], [], []
    item = next((ln for ln in adj["lines"] if ln["name"].split()[0].lower() in q and len(ln["name"].split()[0]) > 3), None)

    if topic == "compare" and other is None:
        out.append("Name the claim to compare with, for example: “Compare with CLM004”.")
    elif topic == "compare":
        o, oa = other.extraction["fields"], other.adjudication
        out.append(f"{claim.id} and {other.id} side by side:")
        for k, label in (("patient_name", "Patient"), ("hospital", "Hospital"), ("diagnosis", "Diagnosis"), ("admission_date", "Admission"), ("bill_no", "Bill number"), ("total_billed", "Billed")):
            a, b = (d[k]["value"] if k in d else "not found" for d in (fields, o))
            if k == "total_billed":
                a, b = (inr(v) if v != "not found" else v for v in (a, b))
            out.append(f"• {label}: {a} / {b}{' (same)' if a == b else ''}")
        out.append(f"• Payable: {inr(adj['payable_amount'])} ({adj['decision']}) / {inr(oa['payable_amount'])} ({oa['decision']})")
        src.calc(f"Adjudication of {claim.id}"); src.calc(f"Adjudication of {other.id}")
    elif topic == "missing":
        names = {"bill": "hospital bill", "discharge_summary": "discharge summary", "id": "member ID card", "prescription": "prescription"}
        md = [names[d] for d in x["missing_documents"]]
        out.append(("Not found among the uploaded files: " + ", ".join(md) + ".") if md else "The bill, discharge summary, prescription and member ID card are all present.")
        out.append(f"Clause 7.1 lists what a claim needs {src.clause(plan, '7.1')}.")
        if x["missing"]:
            out.append("Fields that could not be read: " + ", ".join(k.replace("_", " ") for k in x["missing"]) + ".")
        if not any(d.doc_type == "lab_report" for d in claim.documents):
            out.append("No investigation report was recognised.")
    elif topic == "fraud":
        if not claim.flags:
            out.append("No fraud check fired on this claim. The checks cover duplicate bills, impossible dates, total mismatch and patient identity.")
        for f in claim.flags:
            refs = "".join(src.doc({**e, "page": e["page"]}, e["label"]) for e in f.evidence[:3])
            out.append(f"{f.explanation} {refs}")
            out.append(f"Status: {f.category.replace('_', ' ')}, {f.verification}. {src.clause(plan, '7.4')}")
    elif item and topic in ("deduction", "calculation", "clause", None):
        i = x["line_items"][item["index"]]
        out.append(f"{item['name'].capitalize()}: billed {inr(item['original'])}, allowed {inr(item['allowed'])}. {item['explanation']} "
                   f"Calculation: {item['calculation']}. {src.doc(i, 'Bill')} {src.clause(plan, item['clause'])}")
    elif topic in ("deduction", "calculation", "decision"):
        ref = src.calc("Rules engine calculation")
        if topic == "decision":
            out.append(f"The recommendation is {adj['decision']}. Reasons: " + "; ".join(adj["reasons"] or ["the bill is payable in full"]) + f". {ref}")
        out.append(f"Itemised charges add up to {inr(s['line_item_total'])} {src.doc(fields['total_billed'], 'Bill') if 'total_billed' in fields else ''}.")
        for st in adj["steps"]:
            out.append(f"• {st['title']}: −{inr(st['deduction'])}, leaving {inr(st['after'])}. {st['calculation']} {src.clause(plan, st['clause'])}")
        if not adj["steps"]:
            out.append("No deduction applies.")
        out.append(f"Payable: {inr(adj['payable_amount'])}. {ref}")
    elif topic == "clause":
        its = [i for i in interpretations(x, adj, member) if i["applies"]]
        hits = search_clauses(question, member["plan"], 2) if not its else []
        for i in its:
            out.append(f"• Clause {i['clause']}: {i['interpretation']} {src.clause(plan, i['clause'])}")
        for h in hits:
            out.append(f"• Clause {h['clause']}: “{h['text']}” {src.clause(plan, h['clause'])}")
        if not out:
            out.append("No clause changes the amount on this claim.")
    elif topic == "facts":
        for k, label in (("patient_name", "Patient"), ("age", "Age"), ("hospital", "Hospital"), ("diagnosis", "Diagnosis"), ("procedure", "Procedure"),
                         ("admission_date", "Admitted"), ("discharge_date", "Discharged"), ("bill_no", "Bill number")):
            if k in fields:
                out.append(f"• {label}: {fields[k]['value']} {src.doc(fields[k], label)}")
            else:
                unsure.append(f"{label} was not found in the documents.")
        if re.search("medicine|prescri", q):
            for m in x["medicines"]:
                out.append(f"• Prescribed (as read from handwriting): {m['value']} {src.doc(m, 'Prescription')}")
    else:
        hits = search_clauses(question, member["plan"], 3)
        if hits:
            out.append("I can only answer from this claim's records and the policy. The closest wording is:")
            out += [f"• Clause {h['clause']}: “{h['text']}” {src.clause(plan, h['clause'])}" for h in hits]
        else:
            out.append("I cannot answer that from this claim's documents, calculation or policy.")

    unsure += [r for r in adj["review"]][:3]
    text, engine = "\n".join(out), "records"
    if llm.enabled() and get_settings().llm_rewrite_answers and topic not in (None, "compare"):
        said = llm.chat("Rewrite the FACTS as a short answer to the officer's QUESTION. Use only the FACTS. Keep every amount and every "
                        "source marker like [1]. Do not add advice, numbers or clauses.", f"QUESTION: {question}\n\nFACTS:\n{text}")
        if said and llm.grounded(said, text) and set(re.findall(r"\[\d+\]", text)) <= set(re.findall(r"\[\d+\]", said)):
            text, engine = said, "language model over records"
    return {"answer": text, "sources": src.items, "uncertain": unsure, "engine": engine, "suggestions": SUGGESTIONS}
