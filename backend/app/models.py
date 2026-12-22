from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class TestSuite(Base):
    __tablename__ = "test_suites"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    suite_type: Mapped[str] = mapped_column(String(24), default="mixed", nullable=False)  # ui | api | mixed
    tags: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    test_cases: Mapped[list[TestCase]] = relationship(
        "TestCase", back_populates="suite", cascade="all, delete-orphan", order_by="TestCase.id"
    )


class TestCase(Base):
    __tablename__ = "test_cases"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    suite_id: Mapped[int] = mapped_column(ForeignKey("test_suites.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    test_type: Mapped[str] = mapped_column(String(16), default="api", nullable=False)  # ui | api
    category: Mapped[str] = mapped_column(String(24), default="positive", nullable=False)  # positive | negative | boundary | security
    priority: Mapped[str] = mapped_column(String(8), default="P1", nullable=False)  # P0 | P1 | P2
    config: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    source: Mapped[str] = mapped_column(String(24), default="manual", nullable=False)  # seeded | manual | ai_generated
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    suite: Mapped[TestSuite] = relationship("TestSuite", back_populates="test_cases")


class TestRun(Base):
    __tablename__ = "test_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    suite_id: Mapped[int | None] = mapped_column(ForeignKey("test_suites.id", ondelete="SET NULL"), nullable=True, index=True)
    suite_name: Mapped[str] = mapped_column(String(200), nullable=False)
    trigger: Mapped[str] = mapped_column(String(24), default="suite", nullable=False)  # suite | single | all | ci
    status: Mapped[str] = mapped_column(String(24), default="queued", nullable=False)  # queued | running | passed | failed | error
    target_mode: Mapped[str] = mapped_column(String(32), default="healthy", nullable=False)  # healthy | faulted
    active_faults: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    total_tests: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    passed_tests: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    failed_tests: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_tests: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    duration_ms: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    results: Mapped[list[TestResult]] = relationship(
        "TestResult", back_populates="run", cascade="all, delete-orphan", order_by="TestResult.id"
    )


class TestResult(Base):
    __tablename__ = "test_results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("test_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    test_case_id: Mapped[int | None] = mapped_column(ForeignKey("test_cases.id", ondelete="SET NULL"), nullable=True, index=True)
    test_name: Mapped[str] = mapped_column(String(200), nullable=False)
    test_type: Mapped[str] = mapped_column(String(16), default="api", nullable=False)
    category: Mapped[str] = mapped_column(String(24), default="positive", nullable=False)
    priority: Mapped[str] = mapped_column(String(8), default="P1", nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="passed", nullable=False)  # passed | failed | error
    duration_ms: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    error_message: Mapped[str] = mapped_column(Text, default="", nullable=False)
    stack_trace: Mapped[str] = mapped_column(Text, default="", nullable=False)
    console_errors: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    steps: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    request_snapshot: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    response_snapshot: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    assertions_result: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    screenshot_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    triage_status: Mapped[str] = mapped_column(String(24), default="open", nullable=False)  # open | bug | flaky | env | resolved
    triage_notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    run: Mapped[TestRun] = relationship("TestRun", back_populates="results")


class FaultState(Base):
    __tablename__ = "fault_states"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    broken_checkout: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    invalid_discount: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    slow_api: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    order_500: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    missing_validation: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    broken_search: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    latency_ms: Mapped[int] = mapped_column(Integer, default=1200, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    def to_dict(self) -> dict:
        return {
            "broken_checkout": self.broken_checkout,
            "invalid_discount": self.invalid_discount,
            "slow_api": self.slow_api,
            "order_500": self.order_500,
            "missing_validation": self.missing_validation,
            "broken_search": self.broken_search,
            "latency_ms": self.latency_ms,
        }

    def active_names(self) -> list[str]:
        flags = [
            "broken_checkout",
            "invalid_discount",
            "slow_api",
            "order_500",
            "missing_validation",
            "broken_search",
        ]
        return [name for name in flags if getattr(self, name)]

    @property
    def mode(self) -> str:
        return "faulted" if self.active_names() else "healthy"


class GenerationHistory(Base):
    __tablename__ = "generation_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    input_type: Mapped[str] = mapped_column(String(24), default="user_story", nullable=False)
    source_title: Mapped[str] = mapped_column(String(200), default="Untitled Spec", nullable=False)
    raw_input: Mapped[str] = mapped_column(Text, default="", nullable=False)
    provider: Mapped[str] = mapped_column(String(24), default="rules", nullable=False)
    generated_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
