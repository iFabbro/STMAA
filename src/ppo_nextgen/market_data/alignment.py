"""Explicit multi-asset session alignment for PPO NextGen OHLCV data."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
import re
from typing import Literal

from .calendar import nyse_session_bounds, nyse_session_dates
from .models import BarRecord
from .validation import validate_bar_batch

AlignedStatus = Literal[
    "tradable", "non_tradable", "halted_no_trade",
    "pre_listing", "post_delisting", "provider_missing",
]


@dataclass(frozen=True, slots=True)
class InstrumentCoverage:
    """Point-in-time active interval for one instrument; end date is inclusive."""

    instrument_id: str
    active_from: date
    source: str
    source_sha256: str
    active_through: date | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.instrument_id, str) or not self.instrument_id.strip():
            raise ValueError("instrument_id must be non-empty")
        if not isinstance(self.active_from, date) or isinstance(self.active_from, datetime):
            raise ValueError("active_from must be a date")
        if not isinstance(self.source, str) or not self.source.strip():
            raise ValueError("coverage source must be non-empty")
        if not isinstance(self.source_sha256, str) or not re.fullmatch(
            r"[0-9a-f]{64}", self.source_sha256
        ):
            raise ValueError("coverage source_sha256 must be a lowercase SHA-256 digest")
        if self.active_through is not None:
            if not isinstance(self.active_through, date) or isinstance(
                self.active_through, datetime
            ):
                raise ValueError("active_through must be a date or None")
            if self.active_through < self.active_from:
                raise ValueError("active_through precedes active_from")


@dataclass(frozen=True, slots=True)
class SessionStatusEvidence:
    """Sourced evidence for a session with no tradable bar."""

    status: Literal["halted_no_trade"]
    source: str
    source_sha256: str

    def __post_init__(self) -> None:
        import re

        if self.status != "halted_no_trade":
            raise ValueError("unsupported missing-session evidence status")
        if not isinstance(self.source, str) or not self.source.strip():
            raise ValueError("source must be non-empty")
        if not isinstance(self.source_sha256, str) or not re.fullmatch(
            r"[0-9a-f]{64}", self.source_sha256
        ):
            raise ValueError("source_sha256 must be a lowercase SHA-256 digest")


@dataclass(frozen=True, slots=True)
class AlignedCell:
    instrument_id: str
    session_date: date
    status: AlignedStatus
    bar: BarRecord | None = None
    evidence: SessionStatusEvidence | None = None


@dataclass(frozen=True, slots=True)
class AlignmentResult:
    """Date-major panel; missing active sessions remain explicit quality failures."""

    cells: tuple[AlignedCell, ...]

    @property
    def quality_failures(self) -> tuple[tuple[str, date], ...]:
        return tuple(
            (cell.instrument_id, cell.session_date)
            for cell in self.cells
            if cell.status == "provider_missing"
        )

    @property
    def is_complete(self) -> bool:
        return not self.quality_failures


class MissingSessionDataError(ValueError):
    """Raised by default when an active expected session has no sourced observation."""

    def __init__(self, result: AlignmentResult) -> None:
        self.result = result
        missing = result.quality_failures
        super().__init__(
            f"{len(missing)} active instrument/session observations are missing"
        )


def align_multi_asset_bars(
    records: Sequence[BarRecord],
    coverage: Sequence[InstrumentCoverage],
    session_dates: Sequence[date],
    *,
    status_evidence: Mapping[tuple[str, date], SessionStatusEvidence] | None = None,
    fail_on_missing: bool = True,
) -> AlignmentResult:
    """Align assets on supplied NYSE sessions without filling or fabricating bars.

    session_dates must contain the complete expected NYSE session sequence for
    the requested interval. A missing active-session bar is provider_missing
    unless sourced halt/no-trade evidence is supplied. The default is fail-closed.
    """
    if not isinstance(records, Sequence) or isinstance(records, (str, bytes)):
        raise ValueError("records must be a sequence")
    if not isinstance(coverage, Sequence) or not coverage:
        raise ValueError("coverage must be a non-empty sequence")
    if not isinstance(session_dates, Sequence) or not session_dates:
        raise ValueError("session_dates must be a non-empty sequence")
    if not isinstance(fail_on_missing, bool):
        raise ValueError("fail_on_missing must be a boolean")

    coverage_by_id: dict[str, InstrumentCoverage] = {}
    for item in coverage:
        if not isinstance(item, InstrumentCoverage):
            raise ValueError("coverage entries must be InstrumentCoverage")
        if item.instrument_id in coverage_by_id:
            raise ValueError("duplicate instrument coverage")
        coverage_by_id[item.instrument_id] = item

    normalized_dates: list[date] = []
    for day in session_dates:
        if not isinstance(day, date) or isinstance(day, datetime):
            raise ValueError("session_dates entries must be dates")
        if nyse_session_bounds(day) is None:
            raise ValueError(f"{day.isoformat()} is not an NYSE session")
        normalized_dates.append(day)
    if normalized_dates != sorted(set(normalized_dates)):
        raise ValueError("session_dates must be unique and strictly increasing")
    expected_dates = nyse_session_dates(
        normalized_dates[0], normalized_dates[-1] + timedelta(days=1)
    )
    if tuple(normalized_dates) != expected_dates:
        raise ValueError("session_dates omit an expected NYSE session")

    validate_bar_batch(records)
    sessions = set(normalized_dates)
    bars: dict[tuple[str, date], BarRecord] = {}
    for bar in records:
        if bar.instrument_id not in coverage_by_id:
            raise ValueError("bar instrument is absent from point-in-time coverage")
        key = (bar.instrument_id, bar.session_date)
        if bar.session_date not in sessions:
            raise ValueError("bar session is outside the requested session range")
        active = coverage_by_id[bar.instrument_id]
        if bar.session_date < active.active_from or (
            active.active_through is not None
            and bar.session_date > active.active_through
        ):
            raise ValueError("bar session conflicts with instrument active dates")
        bars[key] = bar

    if status_evidence is None:
        evidence_map = {}
    elif not isinstance(status_evidence, Mapping):
        raise ValueError("status_evidence must be a mapping")
    else:
        evidence_map = status_evidence
    for key, evidence in evidence_map.items():
        if (
            not isinstance(key, tuple)
            or len(key) != 2
            or key[0] not in coverage_by_id
            or key[1] not in sessions
        ):
            raise ValueError("session status evidence has an unknown instrument/session")
        if not isinstance(evidence, SessionStatusEvidence):
            raise ValueError("status evidence entries must be SessionStatusEvidence")
        coverage_item = coverage_by_id[key[0]]
        if key[1] < coverage_item.active_from or (
            coverage_item.active_through is not None
            and key[1] > coverage_item.active_through
        ):
            raise ValueError("status evidence conflicts with instrument active dates")
        if key in bars:
            raise ValueError("status evidence conflicts with an existing bar")

    cells: list[AlignedCell] = []
    for day in normalized_dates:
        for instrument_id, active in coverage_by_id.items():
            key = (instrument_id, day)
            if day < active.active_from:
                cells.append(AlignedCell(instrument_id, day, "pre_listing"))
                continue
            if active.active_through is not None and day > active.active_through:
                cells.append(AlignedCell(instrument_id, day, "post_delisting"))
                continue
            bar = bars.get(key)
            if bar is not None:
                cells.append(
                    AlignedCell(
                        instrument_id, day,
                        "tradable" if bar.status == "tradable" else "non_tradable",
                        bar=bar,
                    )
                )
                continue
            evidence = evidence_map.get(key)
            if evidence is not None:
                cells.append(
                    AlignedCell(instrument_id, day, "halted_no_trade", evidence=evidence)
                )
            else:
                cells.append(AlignedCell(instrument_id, day, "provider_missing"))

    result = AlignmentResult(tuple(cells))
    if fail_on_missing and not result.is_complete:
        raise MissingSessionDataError(result)
    return result
