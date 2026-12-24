"""Is a hospital in Starr's network? Starr has given no list, so officers build one: the answer they give on a claim is
kept for the hospital and used for its later claims. Evaluation claims bring their own answer in the request.

Kept in the settings table, so this needed no database change and the previous version can still be started."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Claim, Setting, now
from .extraction.text import confusable_key

PREFIX = "hospital:"


def key_for(hospital: str | None) -> str | None:
    k = confusable_key(hospital or "")
    return PREFIX + k[:70] if k else None


def lookup(db: Session, hospital: str | None) -> dict | None:
    k = key_for(hospital)
    row = db.get(Setting, k) if k else None
    return row.value if row else None


def of_claim(db: Session, c: Claim, extraction: dict) -> bool | None:
    if c.source == "eval":
        return extraction.get("network")
    known = lookup(db, (extraction["fields"].get("hospital") or {}).get("value"))
    return known["in_network"] if known else None


def save(db: Session, hospital: str, in_network: bool, officer: str) -> None:
    db.merge(Setting(key=key_for(hospital), value={"hospital": hospital, "in_network": in_network, "set_by": officer, "set_at": now().isoformat()}))


def register(db: Session) -> list[dict]:
    return [s.value for s in db.scalars(select(Setting).where(Setting.key.startswith(PREFIX)).order_by(Setting.key))]
