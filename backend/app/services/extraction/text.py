"""Normalisation helpers. Every function returns None when it cannot read a value: nothing is guessed."""
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from difflib import SequenceMatcher


def squash(s: str) -> str:
    """Lower-case letters and digits only. OCR drops spaces unpredictably, so labels are compared squashed."""
    return re.sub(r"[^a-z0-9]", "", s.lower())


_CONFUSABLE = str.maketrans({"l": "i", "1": "i", "|": "i", "!": "i", "j": "i", "0": "o", "5": "s", "8": "b"})


def confusable_key(s: str) -> str:
    """Two strings with the same key differ only by glyphs OCR cannot tell apart (Iyer / lyer)."""
    return re.sub(r"[^a-z]", "", s.lower().translate(_CONFUSABLE)).replace("rn", "m")


def similarity(a: str, b: str) -> float:
    return SequenceMatcher(None, confusable_key(a), confusable_key(b)).ratio()


def parse_date(s: str | None) -> date | None:
    if not s:
        return None
    t = s.strip().replace("O", "0").replace("o", "0").replace("l", "1").replace("I", "1")
    if m := re.search(r"(\d{4})\s*[-/.]\s*(\d{1,2})\s*[-/.]\s*(\d{1,2})", t):
        y, mo, d = map(int, m.groups())
    elif m := re.search(r"(\d{1,2})\s*[-/.]\s*(\d{1,2})\s*[-/.]\s*(\d{4})", t):  # Indian order: day first
        d, mo, y = map(int, m.groups())
    else:
        if m := re.search(r"(\d{1,2})[\s\-]*([A-Za-z]{3})[a-z]*[\s\-,]*(\d{4})", s):
            for fmt in ("%d %b %Y",):
                try:
                    return datetime.strptime(" ".join(m.groups()), fmt).date()
                except ValueError:
                    return None
        return None
    try:
        return date(y, mo, d)
    except ValueError:
        return None


def parse_amount(s: str | None) -> Decimal | None:
    if not s:
        return None
    t = re.sub(r"(?i)^(rs|inr|₹)\.?\s*", "", s.strip())
    t = t.replace("O", "0").replace("o", "0").replace(" ", "")
    # "4.800.00" / "4,800,00": the last two digits after a separator are paise
    if m := re.fullmatch(r"(\d{1,3}(?:[.,]\d{2,3})*|\d+)[.,](\d{2})", t):
        t = re.sub(r"[.,]", "", m[1]) + "." + m[2]
    elif re.fullmatch(r"\d{1,3}(?:[.,]\d{2,3})+|\d+", t):
        t = re.sub(r"[.,]", "", t)
    else:
        return None
    try:
        return Decimal(t)
    except InvalidOperation:
        return None


def split_name(s: str) -> str:
    """AshaExample -> Asha Example. Raw OCR text is always stored next to this."""
    s = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", re.sub(r"[^A-Za-z.\s'\-\u0900-\u097F]", "", s))
    return re.sub(r"\s+", " ", s).strip(" .-")


def name_matches(read: str, reference: str) -> bool:
    return confusable_key(read) == confusable_key(reference)
