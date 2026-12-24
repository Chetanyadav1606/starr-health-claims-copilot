"""Turn OCR lines into typed fields, keeping document, page, box and confidence for each value.

Layout is handled geometrically (label on the left, value on the same de-skewed row), not by template
coordinates, so the same code reads bills, summaries, cards and photos.
"""
import re
from dataclasses import asdict, dataclass, field
from difflib import SequenceMatcher

from .ocr import Line, PageOCR
from .text import parse_amount, parse_date, split_name, squash

BILL, SUMMARY, RX, ID, OTHER = "bill", "discharge_summary", "prescription", "id", "other"


@dataclass
class Value:
    value: object
    raw: str
    confidence: float
    page: int
    box: list[float]
    document_id: int | None = None
    document: str | None = None
    doc_type: str | None = None

    def to_dict(self):
        d = asdict(self)
        if hasattr(self.value, "isoformat"):
            d["value"] = self.value.isoformat()
        elif self.value.__class__.__name__ == "Decimal":
            d["value"] = float(self.value)
        return d


@dataclass
class ParsedDoc:
    doc_type: str
    type_confidence: float
    subtype: str | None = None
    fields: dict[str, Value] = field(default_factory=dict)
    line_items: list[dict] = field(default_factory=list)
    unparsed_rows: list[dict] = field(default_factory=list)
    medicines: list[Value] = field(default_factory=list)
    pages: list[int] = field(default_factory=list)


# ---- classification ------------------------------------------------------------------------------
SIGNS = {
    BILL: ["finalbill", "invoice", "billno", "billdate", "gstin", "particulars", "amountrs", "total"],
    SUMMARY: ["dischargesummary", "courseinhospital", "treatingdoctor", "dateofadmission", "dateofdischarge", "procedure"],
    ID: ["starrhealthinsurance", "member", "suminsured", "plan", "dob"],
    RX: ["mbbs", "rx", "tab", "cap", "syp"],
}
LAB = ["haemoglobin", "hemoglobin", "wbc", "platelets", "creatinine", "diagnosticslab", "collected"]
NEED = {BILL: 3, SUMMARY: 3, ID: 3, RX: 2}


def classify(pages: list[PageOCR]) -> tuple[str, float, str | None]:
    text = [squash(ln.text) for p in pages for ln in p.lines]
    blob = "|".join(text)
    if not blob:
        return OTHER, 0.0, "unreadable"
    score = {}
    for t, signs in SIGNS.items():
        if t == RX:
            hits = ("mbbs" in blob) + any(x.startswith("rx") for x in text) + any(
                re.match(r"(rx)?(tab|cap|syp|inj)", x) for x in text)
            score[t] = hits / 3
        else:
            score[t] = sum(s in blob for s in signs) / len(signs)
    lab = sum(s in blob for s in LAB) / 4
    best = max(score, key=score.get)
    need = {RX: 2 / 3}.get(best, NEED[best] / len(SIGNS[best]))
    if lab >= 0.5 and lab > score[best]:
        return OTHER, round(min(1.0, lab), 2), "lab_report"
    if score[best] < need:
        return OTHER, round(1 - score[best], 2), "unclassified"
    return best, round(min(1.0, score[best]), 2), None


# ---- geometry ------------------------------------------------------------------------------------
def rows(page: PageOCR) -> list[list[Line]]:
    """Group lines whose de-skewed centres are on the same row."""
    out: list[list[Line]] = []
    for ln in sorted(page.lines, key=lambda l: l.y):
        if out and abs(ln.y - sum(x.y for x in out[-1]) / len(out[-1])) < 0.45 * max(18.0, min(ln.h, out[-1][0].h)):
            out[-1].append(ln)
        else:
            out.append([ln])
    return [sorted(r, key=lambda l: l.x) for r in out]


LABELS = {
    "patient_name": ["name", "patient", "patientname", "member", "membername"],
    "age": ["age"], "gender": ["sex", "gender"], "age_sex": ["agesex"],
    "patient_id": ["ipno", "ipnumber", "uhid", "mrn"],
    "policy_number": ["policyno", "policynumber"],
    "admission_date": ["dateofadmission", "admitted", "admissiondate"],
    "discharge_date": ["dateofdischarge", "discharged", "dischargedate"],
    "diagnosis": ["diagnosis"], "procedure": ["procedure"], "treating_doctor": ["treatingdoctor"],
    "bill_no": ["billno", "billnumber", "invoiceno"], "bill_date": ["billdate"], "room": ["room"],
    "dob": ["dob", "dateofbirth"], "plan": ["plan"], "sum_insured": ["suminsured"],
    "rx_date": ["date"], "collected": ["collected"],
}
_LABEL_INDEX = {alias: key for key, aliases in LABELS.items() for alias in aliases}


def match_label(s: str) -> str | None:
    q = squash(s)
    if q in _LABEL_INDEX:
        return _LABEL_INDEX[q]
    if len(q) >= 6:
        best = max(_LABEL_INDEX, key=lambda a: SequenceMatcher(None, a, q).ratio())
        if SequenceMatcher(None, best, q).ratio() >= 0.86:
            return _LABEL_INDEX[best]
    return None


def pairs(page: PageOCR) -> list[tuple[str, str, float, list[float]]]:
    """(label key, value text, confidence, box) for each 'Label:  value' found on the page."""
    out = []
    for row in rows(page):
        if any(squash(l.text) in ("particulars", "amountrs") for l in row):
            break  # the charges table follows; "Diagnostics" there must not be read as "Diagnosis"
        i = 0
        while i < len(row):
            ln = row[i]
            # "Patient:Asha Example Collected:2026-11-21" is one OCR line holding two pairs
            parts = re.split(r"(?=\b(?:Collected|Date)\s*[:;])", ln.text) if ":" in ln.text else [ln.text]
            parts = [p for q in parts for p in re.split(r"(?=Collected\s*[:;])", q) if p.strip()]
            used = False
            for part in parts:
                m = re.match(r"\s*([A-Za-z /.]+?)\s*[:;]\s*(.+)$", part)
                if m and (k := match_label(m[1])):
                    out.append((k, m[2].strip(), ln.conf, ln.box))
                    used = True
            if not used and (k := match_label(ln.text)) and i + 1 < len(row):
                v = row[i + 1]
                out.append((k, v.text.strip(" :"), v.conf, v.box))
                i += 1
            i += 1
    return out


# ---- line items ----------------------------------------------------------------------------------
ITEM_CATEGORIES = {
    "room_rent": ["room rent", "icu charges", "bed charges", "icu room rent"],
    "nursing": ["nursing charges"], "doctor_visit": ["doctor visit charges", "consultation charges"],
    "surgeon": ["surgeon fees"], "anaesthetist": ["anaesthetist fees", "anesthetist fees"],
    "ot": ["ot charges", "operation theatre charges"],
    "pharmacy": ["pharmacy", "medicines"], "implants": ["implants", "implant", "intraocular lens"],
    "consumables": ["consumables"], "diagnostics": ["diagnostics", "investigations"],
    "non_payable": ["admission kit", "toiletries", "attendant charges", "documentation charges", "gloves",
                    "diet charges for attendant", "telephone charges", "cosmetic charges"],
}
_ITEMS = {squash(n): (cat, n) for cat, names in ITEM_CATEGORIES.items() for n in names}


def categorise(label: str) -> tuple[str, str, float]:
    """(category, canonical name, match score). 'unknown' is a valid answer: it sends the line to an officer."""
    q = squash(label)
    if q in _ITEMS:
        return (*_ITEMS[q], 1.0)
    best = max(_ITEMS, key=lambda a: SequenceMatcher(None, a, q).ratio())
    r = SequenceMatcher(None, best, q).ratio()
    if r >= 0.84:
        return (*_ITEMS[best], round(r, 2))
    return "unknown", re.sub(r"(?<=[a-z])(?=[A-Z])", " ", label).strip(), round(r, 2)


def parse_room(text: str) -> dict | None:
    """'Single room @ Rs 5,000/day x 6' -> type, rate, days. The multiply sign is often lost, so digits decide."""
    m = re.search(r"^(.*?)@\s*(?:Rs|INR|₹)?\.?\s*([\dOo,.]+)\s*/\s*day\s*\D{0,3}\s*(\d+)?", text, re.I)
    if not m:
        return None
    rate = parse_amount(m[2])
    if rate is None:
        return None
    return {"room_type": "icu" if "icu" in squash(m[1]) else "normal", "label": respace(split_name(m[1])) or m[1],
            "rate": rate, "days": int(m[3]) if m[3] else None}


def parse_bill_table(page: PageOCR, continued=False) -> tuple[list[dict], Value | None, list[dict]]:
    """continued: the charges table started on an earlier page, so a page without a table heading is all charges."""
    items, total, unparsed = [], None, []
    in_table = continued and not any("particulars" in squash(l.text) for l in page.lines)
    for row in rows(page):
        joined = squash(" ".join(l.text for l in row))
        if "particulars" in joined or "amountrs" in joined:
            in_table = True
            continue
        if not in_table:
            continue
        amt_line = row[-1]
        amount = parse_amount(amt_line.text) if len(row) > 1 else None
        label = " ".join(l.text for l in row[:-1]) if amount is not None else " ".join(l.text for l in row)
        if amount is None:
            # label and amount fused into one OCR line
            m = re.match(r"^(.*?[A-Za-z])\s*([\d,.]+[.,]\d{2})$", label)
            if m and (a := parse_amount(m[2])) is not None:
                label, amount = m[1], a
        if "authorised" in joined or "signatory" in joined:
            break
        if amount is None:
            if len(joined) > 3:
                unparsed.append({"text": label, "page": page.page, "box": row[0].box})
            continue
        box = [min(l.box[0] for l in row), min(l.box[1] for l in row), max(l.box[2] for l in row), max(l.box[3] for l in row)]
        conf = min(l.conf for l in row)
        if squash(label) in ("total", "grandtotal", "totalamount", "netamount"):
            total = Value(amount, amt_line.text, conf, page.page, amt_line.box)
            break
        cat, name, score = categorise(label)
        items.append({"name": name, "raw": label, "category": cat, "match": score, "amount": amount,
                      "confidence": round(conf, 3), "page": page.page, "box": box})
    return items, total, unparsed


# ---- document level --------------------------------------------------------------------------------
ICD = re.compile(r"\(?\s*([A-Za-z]\s*\d{2}(?:[.,]\d)?)\s*\)?\s*$")


def clean_diagnosis(s: str) -> tuple[str, str | None]:
    code = None
    if m := re.search(r"\(\s*([A-Za-z]\d{2}(?:[.,]\d{1,2})?)\s*\)", s):
        code = m[1].upper().replace(",", ".")
    s = re.sub(r"\s*\([^)]*\d[^)]*\)?\s*$", "", s)  # drop the code even when OCR lost its letter
    return respace(re.sub(r"[.\-_]", " ", s)), code


# Vocabulary used only to put back spaces that OCR dropped ("Acuteappendicitis"). It never changes letters.
_VOCAB = sorted("""acute chronic fever dengue typhoid viral pneumonia appendicitis fracture of radius femur tibia humerus
ulna hip cataract senile bilateral both eye right left kidney stones stone renal calculus inguinal hernia repair knee
replacement total hysterectomy uterine fibroid fibroids gastroenteritis cholecystitis cholelithiasis bronchitis asthma
diabetes mellitus hypertension cardiac angina myocardial infarction stroke sepsis urinary tract infection malaria
jaundice hepatitis pancreatitis cellulitis covid osteoarthritis open reduction internal fixation laparoscopic
appendectomy medical management phacoemulsification with iol lol ioi implantation implant surgery surgical ureteroscopy
lithotripsy ureteroscopic hernioplasty mesh abdominal cholecystectomy cosmetic treatment rhinoplasty maternity delivery
caesarean section normal single room shared twin deluxe suite general ward private semi icu hospital clinic nursing home
multispeciality lite apollo sunrise shree sai starr smart health family floater senior care""".split(), key=len, reverse=True)
_VOCAB_SET = set(_VOCAB)


def _covered(low: str) -> bool:
    ok = {0}
    for i in range(len(low)):
        if i in ok:
            ok |= {i + len(w) for w in _VOCAB if low.startswith(w, i)}
    return len(low) in ok


def respace(s: str) -> str:
    """Split run-together words when the whole token is made of known words; otherwise leave it alone."""
    out = []
    toks = []
    for t in s.split():
        toks += [t] if _covered(t.lower()) else re.sub(r"(?<=[a-z])(?=[A-Z])", " ", t).split()
    for tok in toks:
        low, parts = tok.lower(), None
        if low.isalpha() and low not in _VOCAB_SET:
            best = {0: []}
            for i in range(len(low)):
                if i in best:
                    for w in _VOCAB:
                        j = i + len(w)
                        if low.startswith(w, i) and (j not in best or len(best[j]) > len(best[i]) + 1):
                            best[j] = best[i] + [tok[i:j]]
            parts = best.get(len(low))
        out += parts or [tok]
    return " ".join(out).strip()


def _has_total(page: PageOCR) -> bool:
    return any(squash(r[0].text) in ("total", "grandtotal", "totalamount", "netamount") for r in rows(page))


def split_file(pages: list[PageOCR]) -> list[list[PageOCR]]:
    """One uploaded file may hold several documents. Classify every page and start a new document where the type
    changes. A page that cannot be classified continues the one before it, and so does a bill page until the total is reached."""
    groups: list[tuple[str, list[PageOCR]]] = []
    for page in pages:
        dtype, _, sub = classify([page])
        kind = sub if dtype == OTHER else dtype
        if groups:
            last, prev = groups[-1]
            unfinished_bill = last == BILL and kind == BILL and not any(map(_has_total, prev))
            if kind in ("unclassified", "unreadable") or unfinished_bill:
                prev.append(page)
                continue
        groups.append((kind, [page]))
    return [g for _, g in groups]


def parse_file(pages: list[PageOCR]) -> list[ParsedDoc]:
    return [parse_document(g) for g in split_file(pages)] or [parse_document(pages)]


_NOT_DAY_CARE = re.compile(r"\b(?:not|non|no)[\s\-]+(?:an?\s+|as\s+|under\s+)?day[\s\-]*care|\bday[\s\-]*care\b[^:]{0,20}:?\s*\bno\b|\bday[\s\-]*to[\s\-]*day[\s\-]*care", re.I)
_DAY_CARE = re.compile(r"(?<!\d)(?<!\d[\s\-])\bday[\s\-]*care", re.I)
_GLUED = re.compile(r"(?<!sun)(?<!mon)(?<!tues)(?<!wednes)(?<!thurs)(?<!fri)(?<!satur)(?<!holi)(?<!\d)daycare")


def says_day_care(text: str) -> bool:
    """OCR may drop the spaces ("admittedasdaycare"), so the text is also searched without them."""
    if _NOT_DAY_CARE.search(text):
        return False
    return bool(_DAY_CARE.search(text)) or any(_GLUED.search(squash(w)) for w in text.split())


def parse_document(pages: list[PageOCR]) -> ParsedDoc:
    dtype, conf, sub = classify(pages)
    doc = ParsedDoc(dtype, conf, sub, pages=[p.page for p in pages])
    f = doc.fields

    def put(key, value, raw, c, page, box):
        if value is not None and value != "" and key not in f:
            f[key] = Value(value, raw, round(c, 3), page, box)

    for page in pages:
        rs = rows(page)
        if dtype in (BILL, SUMMARY) and rs and page is pages[0]:
            ln = max(rs[0], key=lambda l: l.h)
            put("hospital", respace(ln.text), ln.text, ln.conf, page.page, ln.box)
        for key, raw, c, box in pairs(page):
            if key == "patient_name":
                put(key, split_name(raw), raw, c, page.page, box)
            elif key == "age_sex":
                if m := re.search(r"(\d{1,3})\s*[/|]?\s*([MF])\b", raw.upper()):
                    put("age", int(m[1]), raw, c, page.page, box)
                    put("gender", m[2], raw, c, page.page, box)
            elif key == "age":
                if m := re.match(r"\s*(\d{1,3})", raw):
                    put(key, int(m[1]), raw, c, page.page, box)
            elif key == "gender":
                if m := re.match(r"\s*([MF])", raw.upper()):
                    put(key, m[1], raw, c, page.page, box)
            elif key in ("admission_date", "discharge_date", "bill_date", "dob", "rx_date", "collected"):
                put(key, parse_date(raw), raw, c, page.page, box)
            elif key == "sum_insured":
                put(key, parse_amount(raw), raw, c, page.page, box)
            elif key == "diagnosis":
                d, code = clean_diagnosis(raw)
                put(key, d, raw, c, page.page, box)
                put("icd_code", code, raw, c, page.page, box)
            elif key == "room" and dtype == BILL:
                if r := parse_room(raw):
                    put("room", {**r, "rate": float(r["rate"])}, raw, c, page.page, box)
                else:
                    put("room_text", raw, raw, c, page.page, box)
            elif key == "policy_number":
                put(key, re.sub(r"[^A-Z0-9]", "", raw.upper()), raw, c, page.page, box)
            elif key == "bill_no":
                put(key, re.sub(r"\s", "", raw.upper()), raw, c, page.page, box)
            elif key in ("plan", "procedure"):
                put(key, respace(raw), raw, c, page.page, box)
            else:
                put(key, raw, raw, c, page.page, box)
        if dtype == SUMMARY:
            for row in rs:  # by row, so that "Day care:   No" is read as one statement
                if says_day_care(" ".join(ln.text for ln in row)):
                    ln = next((ln for ln in row if says_day_care(ln.text)), row[0])
                    put("day_care", "Day care", ln.text, ln.conf, page.page, ln.box)
        if dtype == BILL:
            items, total, unparsed = parse_bill_table(page, continued=page is not pages[0] and "total_billed" not in f)
            doc.line_items += items
            doc.unparsed_rows += unparsed
            if total:
                f.setdefault("total_billed", total)
        if dtype == RX:
            for ln in page.lines:
                if squash(ln.text).startswith("rx"):
                    doc.medicines.append(Value(re.sub(r"^\s*R[xX]\s*", "", ln.text), ln.text, ln.conf, page.page, ln.box))
    return doc
