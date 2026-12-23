"""Database tables. JSON columns hold structured stage outputs so every stage stays inspectable."""
from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, Numeric, String, Text, TypeDecorator
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..core.db import Base


def now() -> datetime:
    return datetime.now(timezone.utc)


class UTCDateTime(TypeDecorator):
    """Always hand back UTC: SQLite drops the timezone and PostgreSQL answers in the session's timezone.
    The audit hash covers the timestamp text, so the same moment must always read the same."""
    impl = DateTime(timezone=True)
    cache_ok = True

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(80), unique=True)
    password_hash: Mapped[str] = mapped_column(String(300))
    role: Mapped[str] = mapped_column(String(20), default="officer")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now)


class Claim(Base):
    __tablename__ = "claims"
    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    policy_number: Mapped[str] = mapped_column(String(80), index=True)
    source: Mapped[str] = mapped_column(String(20), default="upload")  # dataset | upload | eval
    # processing: queued -> processing -> ready | failed
    status: Mapped[str] = mapped_column(String(20), default="queued", index=True)
    stage: Mapped[str] = mapped_column(String(30), default="queued")
    progress: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(Text)
    payload_hash: Mapped[str | None] = mapped_column(String(64))
    received_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now, index=True)
    processed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    # denormalised for the queue screen
    patient_name: Mapped[str | None] = mapped_column(String(200))
    hospital: Mapped[str | None] = mapped_column(String(200))
    diagnosis: Mapped[str | None] = mapped_column(String(200))
    claim_type: Mapped[str | None] = mapped_column(String(60))
    plan: Mapped[str | None] = mapped_column(String(40))
    total_billed: Mapped[float | None] = mapped_column(Numeric(14, 2, asdecimal=False))
    payable_amount: Mapped[float | None] = mapped_column(Numeric(14, 2, asdecimal=False))
    recommendation: Mapped[str | None] = mapped_column(String(20))

    # structured stage outputs
    extraction: Mapped[dict | None] = mapped_column(JSON)
    policy_snapshot: Mapped[dict | None] = mapped_column(JSON)
    adjudication: Mapped[dict | None] = mapped_column(JSON)
    timings: Mapped[dict | None] = mapped_column(JSON)
    bill_no: Mapped[str | None] = mapped_column(String(80), index=True)

    # officer side
    officer_status: Mapped[str] = mapped_column(String(20), default="pending", index=True)
    final_amount: Mapped[float | None] = mapped_column(Numeric(14, 2, asdecimal=False))
    assigned_to: Mapped[str | None] = mapped_column(String(80))
    decided_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    documents: Mapped[list["Document"]] = relationship(
        back_populates="claim", order_by="Document.id", cascade="all, delete-orphan")
    flags: Mapped[list["FraudFlag"]] = relationship(
        back_populates="claim", order_by="FraudFlag.id", cascade="all, delete-orphan")


class Document(Base):
    __tablename__ = "documents"
    id: Mapped[int] = mapped_column(primary_key=True)
    claim_id: Mapped[str] = mapped_column(ForeignKey("claims.id"), index=True)
    filename: Mapped[str] = mapped_column(String(255))
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    path: Mapped[str] = mapped_column(String(500))
    mime: Mapped[str] = mapped_column(String(80))
    size: Mapped[int] = mapped_column(Integer)
    page_count: Mapped[int] = mapped_column(Integer, default=1)
    doc_type: Mapped[str | None] = mapped_column(String(40))
    type_confidence: Mapped[float | None] = mapped_column(Float)
    duplicate_of: Mapped[int | None] = mapped_column(Integer)
    ocr: Mapped[list | None] = mapped_column(JSON)
    claim: Mapped[Claim] = relationship(back_populates="documents")


class Job(Base):
    __tablename__ = "jobs"
    id: Mapped[int] = mapped_column(primary_key=True)
    claim_id: Mapped[str] = mapped_column(String(80), index=True)
    state: Mapped[str] = mapped_column(String(20), default="queued", index=True)  # queued|running|done|failed
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    priority: Mapped[int] = mapped_column(Integer, default=5)
    run_after: Mapped[datetime] = mapped_column(UTCDateTime, default=now)
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now)
    started_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime)


class FraudFlag(Base):
    __tablename__ = "fraud_flags"
    id: Mapped[int] = mapped_column(primary_key=True)
    claim_id: Mapped[str] = mapped_column(ForeignKey("claims.id"), index=True)
    flag: Mapped[str] = mapped_column(String(40), index=True)
    severity: Mapped[str] = mapped_column(String(20))
    category: Mapped[str] = mapped_column(String(40))  # confirmed_inconsistency | suspicious_indicator | unverified_anomaly
    explanation: Mapped[str] = mapped_column(Text)
    evidence: Mapped[list] = mapped_column(JSON, default=list)
    related_claims: Mapped[list] = mapped_column(JSON, default=list)
    verification: Mapped[str] = mapped_column(String(20), default="open")  # open | confirmed | dismissed
    verified_by: Mapped[str | None] = mapped_column(String(80))
    note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now)
    claim: Mapped[Claim] = relationship(back_populates="flags")


class Decision(Base):
    __tablename__ = "decisions"
    id: Mapped[int] = mapped_column(primary_key=True)
    claim_id: Mapped[str] = mapped_column(ForeignKey("claims.id"), index=True)
    officer: Mapped[str] = mapped_column(String(80))
    action: Mapped[str] = mapped_column(String(20))  # approve|partial|reject|query
    amount: Mapped[float] = mapped_column(Numeric(14, 2, asdecimal=False))
    is_override: Mapped[bool] = mapped_column(Boolean, default=False)
    reason: Mapped[str | None] = mapped_column(Text)
    recommended: Mapped[str | None] = mapped_column(String(20))
    recommended_amount: Mapped[float | None] = mapped_column(Numeric(14, 2, asdecimal=False))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now)
    # core-system submission of this decision; request_id makes it idempotent
    request_id: Mapped[str] = mapped_column(String(80), unique=True)
    soap_state: Mapped[str] = mapped_column(String(20), default="pending", index=True)  # pending|sending|confirmed|failed
    soap_attempts: Mapped[int] = mapped_column(Integer, default=0)
    soap_reference: Mapped[str | None] = mapped_column(String(80))
    soap_status: Mapped[str | None] = mapped_column(String(40))
    soap_error: Mapped[str | None] = mapped_column(Text)
    reconciled: Mapped[str | None] = mapped_column(String(20))  # matched | mismatch
    reconcile_detail: Mapped[dict | None] = mapped_column(JSON)


class SoapEvent(Base):
    __tablename__ = "soap_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[datetime] = mapped_column(UTCDateTime, default=now, index=True)
    operation: Mapped[str] = mapped_column(String(40))
    claim_id: Mapped[str | None] = mapped_column(String(80), index=True)
    attempt: Mapped[int] = mapped_column(Integer, default=1)
    outcome: Mapped[str] = mapped_column(String(30))  # ok or the fault / transport error code
    http_status: Mapped[int | None] = mapped_column(Integer)
    latency_ms: Mapped[int] = mapped_column(Integer)
    request: Mapped[str] = mapped_column(Text)   # credentials and tokens redacted
    response: Mapped[str | None] = mapped_column(Text)


class AuditEvent(Base):
    """Append-only; each row carries the hash of the previous one so edits are detectable."""
    __tablename__ = "audit_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[datetime] = mapped_column(UTCDateTime, default=now, index=True)
    actor: Mapped[str] = mapped_column(String(80))
    claim_id: Mapped[str | None] = mapped_column(String(80), index=True)
    action: Mapped[str] = mapped_column(String(60), index=True)
    origin: Mapped[str] = mapped_column(String(20))  # extracted|ai|deterministic|officer|system
    old: Mapped[dict | None] = mapped_column(JSON)
    new: Mapped[dict | None] = mapped_column(JSON)
    reason: Mapped[str | None] = mapped_column(Text)
    prev_hash: Mapped[str] = mapped_column(String(64))
    hash: Mapped[str] = mapped_column(String(64))


class PolicyRecord(Base):
    """Last member record fetched from the core system."""
    __tablename__ = "policy_records"
    policy_number: Mapped[str] = mapped_column(String(80), primary_key=True)
    data: Mapped[dict] = mapped_column(JSON)
    fetched_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now)


class EvalRun(Base):
    __tablename__ = "eval_runs"
    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[datetime] = mapped_column(UTCDateTime, default=now)
    label: Mapped[str] = mapped_column(String(120))
    metrics: Mapped[dict] = mapped_column(JSON)
    cases: Mapped[list] = mapped_column(JSON)


class Setting(Base):
    __tablename__ = "settings"
    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[dict] = mapped_column(JSON)
