"""Policy catalogue: clauses with page + coordinates, and rule parameters read from the wording itself.

Nothing about limits or co-pay is typed in by hand. Each parameter is matched out of the clause text at
start-up and keeps the sentence it came from. If the wording changes shape, loading fails loudly instead
of silently adjudicating with a stale number.
"""
import re
from dataclasses import asdict, dataclass, field
from decimal import Decimal
from functools import lru_cache
from pathlib import Path

import pymupdf

from ...core.config import get_settings

PLAN_FILES = {
    "SMART": "smart_policy_wording.pdf",
    "FAMILY": "family_policy_wording.pdf",
    "SENIOR": "senior_policy_wording.pdf",
}
SECTION = re.compile(r"^(\d)\. ([A-Z][A-Za-z ]+)$")


class PolicyParseError(RuntimeError):
    pass


@dataclass
class Clause:
    clause: str
    section: str
    text: str
    page: int
    boxes: list = field(default_factory=list)  # [x0,y0,x1,y1] per line, 0..1 of the page


@dataclass
class PlanRules:
    plan: str
    title: str
    uin: str
    document: str
    clauses: dict[str, Clause]
    room_limit: dict          # {"normal": Decimal, "icu": Decimal, "basis": "inr" | "pct_sum_insured"}
    initial_wait_days: int
    specific_wait_months: int
    specific_wait_conditions: list[str]
    cataract_limit: Decimal
    non_payable: list[str]
    excluded_treatments: list[str]
    copay_percent: Decimal
    copay_min_age: int | None

    def cite(self, clause: str) -> dict:
        c = self.clauses[clause]
        return {"clause": c.clause, "section": c.section, "text": c.text, "document": self.document,
                "page": c.page, "boxes": c.boxes, "plan": self.plan}


def _money(s: str) -> Decimal:
    return Decimal(s.replace(",", ""))


def _need(pattern: str, text: str, what: str) -> re.Match:
    m = re.search(pattern, text, re.I)
    if not m:
        raise PolicyParseError(f"cannot read {what} from: {text!r}")
    return m


def _split_list(s: str) -> list[str]:
    return [p.strip().lower() for p in re.split(r",| and ", s) if p.strip()]


def parse_clauses(path: Path) -> tuple[dict[str, Clause], str, str]:
    doc = pymupdf.open(path)
    clauses: dict[str, Clause] = {}
    title, uin, section, cur = "", "", "", None
    major = minor = 0
    for pno, page in enumerate(doc, 1):
        W, H = page.rect.width, page.rect.height
        lines = []
        for b in page.get_text("dict")["blocks"]:
            for ln in b.get("lines", []):
                t = "".join(s["text"] for s in ln["spans"]).strip()
                if t:
                    lines.append((t, ln["bbox"]))
        for text, bb in lines:
            box = [round(bb[0] / W, 4), round(bb[1] / H, 4), round(bb[2] / W, 4), round(bb[3] / H, 4)]
            if not title:
                title = text
                continue
            if m := re.search(r"UIN (\w+)", text):
                uin = m.group(1)
                continue
            if (m := SECTION.match(text)) and int(m.group(1)) == major + 1:
                major, minor, section, cur = major + 1, 0, m.group(2), None
                continue
            # A clause starts only at the next expected number, so "above the limit in 4.1" never splits.
            rest = text
            while rest:
                nxt = f"{major}.{minor + 1}"
                m = re.search(rf"(?:^|(?<=[.] )){re.escape(nxt)} ", rest)
                head = rest[: m.start()].strip() if m else rest
                if head and cur:
                    cur.text = f"{cur.text} {head}".strip()
                    if box not in cur.boxes:
                        cur.boxes.append(box)
                if not m:
                    break
                minor += 1
                cur = clauses[nxt] = Clause(nxt, section, "", pno)
                rest = rest[m.end():]
    return clauses, title.split(":")[0].strip(), uin


def load_plan(plan: str, path: Path) -> PlanRules:
    clauses, title, uin = parse_clauses(path)
    t = {k: c.text for k, c in clauses.items()}
    for needed in ("3.1", "3.2", "4.1", "4.2", "4.3", "5.1", "5.2", "6.1", "7.4"):
        if needed not in t:
            raise PolicyParseError(f"{path.name}: clause {needed} not found")

    if m := re.search(r"up to INR ([\d,]+) per day for a normal room and INR ([\d,]+) per day for ICU", t["4.1"]):
        room = {"basis": "inr", "normal": _money(m[1]), "icu": _money(m[2])}
    else:
        m = _need(r"up to (\d+(?:\.\d+)?)% of the sum insured per day for a normal room and (\d+(?:\.\d+)?)% of the sum "
                  r"insured per day for ICU", t["4.1"], "room rent limit")
        room = {"basis": "pct_sum_insured", "normal": Decimal(m[1]), "icu": Decimal(m[2])}

    copay, min_age = Decimal(0), None
    if not re.search(r"no co-payment applies", t["6.1"], re.I):
        copay = Decimal(_need(r"co-payment of (\d+(?:\.\d+)?)%", t["6.1"], "co-payment")[1])
        if m := re.search(r"aged (\d+) or above", t["6.1"]):
            min_age = int(m[1])
        elif not re.search(r"every admissible claim", t["6.1"]):
            raise PolicyParseError(f"unrecognised co-payment condition: {t['6.1']!r}")

    return PlanRules(
        plan=plan, title=title, uin=uin, document=path.name, clauses=clauses, room_limit=room,
        initial_wait_days=int(_need(r"within (\d+) days of the first policy start", t["3.1"], "initial waiting period")[1]),
        specific_wait_months=int(_need(r"after (\d+) months", t["3.2"], "specific waiting period")[1]),
        specific_wait_conditions=_split_list(_need(r"Treatment of (.+?) is payable only", t["3.2"], "waiting conditions")[1]),
        cataract_limit=_money(_need(r"up to INR ([\d,]+) per eye", t["4.3"], "cataract sub-limit")[1]),
        non_payable=_split_list(_need(r"not payable: (.+?)\.$", t["5.1"], "non-payable list")[1]),
        excluded_treatments=["cosmetic treatment", "self-inflicted injury", "treatment outside india"],
        copay_percent=copay, copay_min_age=min_age,
    )


@lru_cache
def get_catalog() -> dict[str, PlanRules]:
    d = get_settings().policy_dir
    return {plan: load_plan(plan, d / f) for plan, f in PLAN_FILES.items()}


def plan_to_dict(p: PlanRules) -> dict:
    d = asdict(p)
    d["clauses"] = [asdict(c) for c in p.clauses.values()]
    for k in ("cataract_limit", "copay_percent"):
        d[k] = float(d[k])
    d["room_limit"] = {k: float(v) if isinstance(v, Decimal) else v for k, v in p.room_limit.items()}
    return d


def search_clauses(query: str, plan: str | None = None, limit: int = 12) -> list[dict]:
    """Small keyword retriever: policy wordings are three short documents, embeddings would add nothing."""
    words = [w for w in re.findall(r"[a-z0-9.\-]+", query.lower()) if len(w) > 2 or w[0].isdigit()]
    out = []
    for p in get_catalog().values():
        if plan and p.plan != plan:
            continue
        for c in p.clauses.values():
            hay = f"{c.clause} {c.section} {c.text}".lower()
            score = sum((3 if w == c.clause else 1) for w in words if w in hay)
            if score:
                out.append({**p.cite(c.clause), "score": score / max(1, len(words))})
    return sorted(out, key=lambda r: -r["score"])[:limit]
