"""ServiceForge Dispatcher MCP server (stdio). Design: pipeline/feature2/tool-design.md.

Three narrow tools (one write), two read-only resources, one prompt. The server is a client of the
running ServiceForge backend; it holds no business data and never recomputes the travel buffer.
"""

import asyncio
import json
import os
import re
import sys
import threading
from dataclasses import dataclass
from datetime import datetime
from typing import Annotated, Any, Callable, Mapping, Optional

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ResourceError
from mcp.types import CallToolResult, TextContent, ToolAnnotations
from pydantic import Field

from .client import BackendError, ServiceForgeClient
from .models import AvailabilityResult, PartStock, ReservationResult

MAX_ID = 9_223_372_036_854_775_807
BRIEF_LIMIT_BYTES = 2048
BRIEF_MAX_TECHNICIANS = 10
BRIEF_MAX_RESERVATIONS_PER_JOB = 5
AFTERNOON_START_HOUR = 12
LOCAL_DATE_TIME = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2}(\.\d{1,6})?)?$")

HINT_INPUT = "Fix the input and retry."
HINT_PART = "Check the part id against serviceforge://catalog/parts."
HINT_BRIEF = "Check the id against the dispatch brief."
HINT_CONFLICT = (
    "Do not retry unchanged; check get_part_stock for stock or the dispatch brief for the job's status."
)

INSTRUCTIONS = (
    "ServiceForge dispatcher tools. Check technician availability and part stock before reserving. "
    "reserve_part_for_job is the only write: call it only after the human dispatcher has explicitly "
    "confirmed the exact job, part and quantity."
)

_ID_NOTE = {"minimum": 1}
JobIdArg = Annotated[int, Field(description="Job id, a whole number >= 1.", json_schema_extra=_ID_NOTE)]
PartIdArg = Annotated[
    int,
    Field(description="Numeric part id, >= 1. Resolve a part name from serviceforge://catalog/parts first.",
          json_schema_extra=_ID_NOTE),
]
TechnicianIdArg = Annotated[int, Field(description="Technician id, a whole number >= 1.", json_schema_extra=_ID_NOTE)]
QuantityArg = Annotated[
    int, Field(description="Units to reserve, a whole number >= 1.", json_schema_extra=_ID_NOTE)
]
WindowArg = Annotated[
    str, Field(description="ISO-8601 local date-time without offset, e.g. 2026-12-09T14:00 or 2026-12-09T14:00:00.")
]
ExcludeJobArg = Annotated[
    Optional[int],
    Field(description="Optional existing job id to ignore while checking.", json_schema_extra=_ID_NOTE),
]


@dataclass(frozen=True)
class Settings:
    base_url: str = "http://localhost:8080"
    max_reserve_quantity: int = 5
    max_session_units: int = 10
    timeout_seconds: float = 5.0

    @classmethod
    def from_env(cls, env: Optional[Mapping[str, str]] = None) -> "Settings":
        source = os.environ if env is None else env

        def positive(name: str, default: int) -> int:
            raw = source.get(name)
            if raw is None or raw == "":
                return default
            try:
                value = int(raw)
            except ValueError:
                value = 0
            if value < 1:
                raise ValueError(f"{name} must be a whole number of at least 1")
            return value

        return cls(
            base_url=source.get("SERVICEFORGE_BASE_URL") or cls.base_url,
            max_reserve_quantity=positive("SERVICEFORGE_MAX_RESERVE_QUANTITY", cls.max_reserve_quantity),
            max_session_units=positive("SERVICEFORGE_MAX_SESSION_UNITS", cls.max_session_units),
        )


class SessionBudget:
    """Units this server process may spend on reservations. Taken atomically before the POST."""

    def __init__(self, limit: int):
        self.limit = limit
        self._spent = 0
        self._lock = threading.Lock()

    def take(self, units: int) -> tuple[bool, int]:
        with self._lock:
            remaining = self.limit - self._spent
            if units > remaining:
                return False, remaining
            self._spent += units
            return True, remaining - units

    def refund(self, units: int) -> None:
        with self._lock:
            self._spent = max(0, self._spent - units)

    @property
    def remaining(self) -> int:
        with self._lock:
            return self.limit - self._spent


class BriefError(Exception):
    """The dispatch brief could not be built from the backend's answers."""


def error_result(text: str) -> CallToolResult:
    return CallToolResult(content=[TextContent(type="text", text=text)], isError=True)


def _sentence(message: str) -> str:
    return message.strip().rstrip(".")


def _unexpected(status: Optional[int]) -> str:
    code = status if status is not None else "n/a"
    return f"ServiceForge returned an unexpected response (HTTP {code}); retry later or check the backend log."


def _down(netloc: str) -> str:
    return f"ServiceForge at {netloc} did not respond; is mvn spring-boot:run up?"


def describe_read_failure(tool: str, error: BackendError, netloc: str, hint_404: str) -> str:
    if error.kind == "definitive":
        hints = {400: HINT_INPUT, 404: hint_404, 409: HINT_CONFLICT}
        hint = hints.get(error.status or 0, HINT_INPUT)
        return f"{tool} failed (HTTP {error.status}): {_sentence(error.message)}. {hint}"
    if error.kind == "unreachable" or error.status is None:
        return _down(netloc)
    return _unexpected(error.status)


def describe_write_failure(error: BackendError, netloc: str) -> str:
    tool = "reserve_part_for_job"
    if error.kind == "definitive":
        if error.status == 404:
            hint = HINT_PART if error.message.startswith("No part with id") else HINT_BRIEF
        else:
            hint = {400: HINT_INPUT, 409: HINT_CONFLICT}.get(error.status or 0, HINT_INPUT)
        return f"{tool} failed (HTTP {error.status}): {_sentence(error.message)}. {hint}"
    if error.kind == "unreachable":
        return f"{tool} failed: {_down(netloc)} No reservation was made."
    reason = error.message if error.status is None or error.message == "unreadable response" else f"HTTP {error.status}"
    return (
        f"{tool} outcome unknown ({reason}); the reservation may have been created. "
        "Check the dispatch brief before retrying."
    )


def check_id(name: str, value: int) -> Optional[str]:
    if value < 1:
        return f"{name} must be a whole number of at least 1"
    if value > MAX_ID:
        return f"{name} is too large"
    return None


def check_window(name: str, value: str) -> Optional[str]:
    if not isinstance(value, str) or not LOCAL_DATE_TIME.match(value.strip()):
        return f"{name} must be an ISO-8601 local date-time without offset, e.g. 2026-12-09T14:00"
    try:
        datetime.fromisoformat(value.strip())
    except ValueError:
        return f"{name} is not a valid date-time, e.g. 2026-12-09T14:00"
    return None


def _json(value: Any) -> str:
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False)


def build_brief(client: ServiceForgeClient, now: datetime) -> str:
    """Best-effort snapshot (1 + N + M backend calls, not atomic). Never includes customer names."""
    try:
        raw_technicians = client.get("/api/technicians")
        if not isinstance(raw_technicians, list):
            raise BriefError("technician list is not a list")
        if len(raw_technicians) > BRIEF_MAX_TECHNICIANS:
            raise BriefError(f"more than {BRIEF_MAX_TECHNICIANS} technicians")
        technicians = [{"technicianId": int(t["id"]), "name": str(t["name"])} for t in raw_technicians]

        today = now.date()
        entries: list[tuple[datetime, dict[str, Any]]] = []
        for technician in technicians:
            for job in client.get(f"/api/technicians/{technician['technicianId']}/jobs"):
                start = datetime.fromisoformat(job["startTime"])
                if job["status"] != "SCHEDULED" or start.date() != today or start.hour < AFTERNOON_START_HOUR:
                    continue
                entries.append((start, {
                    "jobId": int(job["id"]),
                    "technicianId": technician["technicianId"],
                    "start": job["startTime"],
                    "end": job["endTime"],
                }))
        entries.sort(key=lambda entry: (entry[0], entry[1]["jobId"]))

        jobs = []
        for _, entry in entries:
            active = [
                {"reservationId": int(r["id"]), "partId": int(r["partId"]), "quantity": int(r["quantity"])}
                for r in client.get(f"/api/jobs/{entry['jobId']}/reservations")
                if r["status"] == "ACTIVE"
            ]
            entry["reservations"] = active[:BRIEF_MAX_RESERVATIONS_PER_JOB]
            entry["reservationsTruncated"] = len(active) > BRIEF_MAX_RESERVATIONS_PER_JOB
            jobs.append(entry)
    except (KeyError, TypeError, ValueError) as error:
        raise BriefError(str(error)) from error

    brief: dict[str, Any] = {
        "date": today.isoformat(),
        "generatedAt": now.isoformat(timespec="seconds"),
        "technicians": technicians,
        "jobs": jobs,
        "truncated": False,
    }
    while len(_json(brief).encode("utf-8")) >= BRIEF_LIMIT_BYTES and brief["jobs"]:
        brief["jobs"].pop()
        brief["truncated"] = True
    text = _json(brief)
    if len(text.encode("utf-8")) >= BRIEF_LIMIT_BYTES:
        raise BriefError("brief exceeds the size limit even without jobs")
    return text


def create_server(
    settings: Optional[Settings] = None,
    client: Optional[ServiceForgeClient] = None,
    clock: Callable[[], datetime] = datetime.now,
) -> MCPServer:
    settings = settings or Settings.from_env()
    client = client or ServiceForgeClient(settings.base_url, settings.timeout_seconds)
    budget = SessionBudget(settings.max_session_units)
    server = MCPServer(name="serviceforge-dispatch", instructions=INSTRUCTIONS)

    # ------------------------------------------------------------------ tools

    @server.tool(
        name="get_technician_availability",
        description=(
            "Use when the dispatcher asks whether a specific technician can take work in a specific time window. "
            "Applies ServiceForge's 45-minute travel buffer (computed by the backend). Input is a technician id "
            "and an ISO-8601 local window, not a name. Pass excludeJobId to ignore one existing job, for example "
            "to ask whether a technician could cover a job's slot if that job's current booking is disregarded."
        ),
        annotations=ToolAnnotations(title="Get technician availability", readOnlyHint=True,
                                    destructiveHint=False, idempotentHint=True, openWorldHint=False),
    )
    async def get_technician_availability(
        technicianId: TechnicianIdArg,
        windowStart: WindowArg,
        windowEnd: WindowArg,
        excludeJobId: ExcludeJobArg = None,
    ) -> AvailabilityResult:
        tool = "get_technician_availability"
        problem = (
            check_id("technicianId", technicianId)
            or check_window("windowStart", windowStart)
            or check_window("windowEnd", windowEnd)
            or (check_id("excludeJobId", excludeJobId) if excludeJobId is not None else None)
        )
        if problem is None and datetime.fromisoformat(windowEnd.strip()) <= datetime.fromisoformat(windowStart.strip()):
            problem = "windowEnd must be after windowStart"
        if problem:
            return error_result(problem)  # type: ignore[return-value]
        query: dict[str, Any] = {"start": windowStart.strip(), "end": windowEnd.strip()}
        if excludeJobId is not None:
            query["excludeJobId"] = excludeJobId
        try:
            data = await asyncio.to_thread(client.get, f"/api/technicians/{technicianId}/availability", query)
        except BackendError as error:
            return error_result(describe_read_failure(tool, error, client.netloc, HINT_BRIEF))  # type: ignore[return-value]
        try:
            return AvailabilityResult(
                technicianId=data["technicianId"], available=data["available"],
                bufferMinutes=data["bufferMinutes"], conflictingJobId=data.get("conflictingJobId"),
                windowStart=windowStart.strip(), windowEnd=windowEnd.strip(),
            )
        except (KeyError, TypeError, ValueError, AttributeError):
            return error_result(_unexpected(200))  # type: ignore[return-value]

    @server.tool(
        name="get_part_stock",
        description=(
            "Use when the dispatcher asks whether a part can be committed to a job. Input is a numeric part id, "
            "not a free-text name. If you only have a name, resolve it first from the "
            "serviceforge://catalog/parts resource. 'available' is on-hand minus active reservations."
        ),
        annotations=ToolAnnotations(title="Get part stock", readOnlyHint=True, destructiveHint=False,
                                    idempotentHint=True, openWorldHint=False),
    )
    async def get_part_stock(partId: PartIdArg) -> PartStock:
        problem = check_id("partId", partId)
        if problem:
            return error_result(problem)  # type: ignore[return-value]
        try:
            data = await asyncio.to_thread(client.get, f"/api/parts/{partId}")
        except BackendError as error:
            return error_result(describe_read_failure("get_part_stock", error, client.netloc, HINT_PART))  # type: ignore[return-value]
        try:
            return PartStock(partId=data["id"], name=data["name"], onHand=data["onHand"], available=data["available"])
        except (KeyError, TypeError, ValueError):
            return error_result(_unexpected(200))  # type: ignore[return-value]

    @server.tool(
        name="reserve_part_for_job",
        description=(
            "Use only after get_part_stock shows enough availability AND the human dispatcher has explicitly "
            "confirmed this exact job, part and quantity. Creates an active reservation; this server cannot "
            "undo it. Limited per call and per session by server-side safety limits."
        ),
        annotations=ToolAnnotations(title="Reserve part for job", readOnlyHint=False, destructiveHint=True,
                                    idempotentHint=False, openWorldHint=False),
    )
    async def reserve_part_for_job(jobId: JobIdArg, partId: PartIdArg, quantity: QuantityArg) -> ReservationResult:
        tool = "reserve_part_for_job"
        problem = check_id("jobId", jobId) or check_id("partId", partId) or check_id("quantity", quantity)
        if problem:
            return error_result(problem)  # type: ignore[return-value]
        if quantity > settings.max_reserve_quantity:
            return error_result(  # type: ignore[return-value]
                f"{tool} failed (limit): quantity {quantity} exceeds the per-call maximum of "
                f"{settings.max_reserve_quantity} (SERVICEFORGE_MAX_RESERVE_QUANTITY)."
            )
        taken, remaining = budget.take(quantity)
        if not taken:
            return error_result(  # type: ignore[return-value]
                f"{tool} failed (limit): session budget exhausted, {remaining} of {budget.limit} units remain, "
                f"requested {quantity} (SERVICEFORGE_MAX_SESSION_UNITS)."
            )
        try:
            data = await asyncio.to_thread(
                client.post, f"/api/jobs/{jobId}/reservations", {"partId": partId, "quantity": quantity}
            )
        except BackendError as error:
            if error.kind in ("definitive", "unreachable"):
                budget.refund(quantity)  # nothing was committed
            return error_result(describe_write_failure(error, client.netloc))  # type: ignore[return-value]
        try:
            return ReservationResult(
                reservationId=data["id"], jobId=data["jobId"], partId=data["partId"],
                partName=data["partName"], quantity=data["quantity"], status=data["status"],
                createdAt=data["createdAt"],
            )
        except (KeyError, TypeError, ValueError):
            return error_result(  # type: ignore[return-value]
                f"{tool} outcome unknown (unexpected response); the reservation may have been created. "
                "Check the dispatch brief before retrying."
            )

    # -------------------------------------------------------------- resources

    @server.resource(
        "serviceforge://catalog/parts",
        name="parts-catalog",
        description="Parts reference list (partId, name, onHand). Use it to resolve a part name to an id. "
                    "Live availability is get_part_stock.",
        mime_type="application/json",
    )
    async def parts_catalog() -> str:
        try:
            data = await asyncio.to_thread(client.get, "/api/parts")
        except BackendError as error:
            raise ResourceError(describe_read_failure("parts catalog", error, client.netloc, HINT_PART)) from None
        try:
            return _json([{"partId": p["id"], "name": p["name"], "onHand": p["onHand"]} for p in data])
        except (KeyError, TypeError):
            raise ResourceError(_unexpected(200)) from None

    @server.resource(
        "serviceforge://session/dispatch-brief",
        name="dispatch-brief",
        description="Best-effort snapshot of today's afternoon jobs, technicians and active reservations "
                    "(under 2 KB, no customer names).",
        mime_type="application/json",
    )
    async def dispatch_brief() -> str:
        try:
            return await asyncio.to_thread(build_brief, client, clock())
        except BackendError as error:
            raise ResourceError(describe_read_failure("dispatch brief", error, client.netloc, HINT_BRIEF)) from None
        except BriefError:
            raise ResourceError(_unexpected(200)) from None

    # ----------------------------------------------------------------- prompt

    @server.prompt(
        name="prep-job-dispatch",
        description="Check who could cover a job's window and whether a part is in stock, then ask the "
                    "dispatcher to confirm before any reservation.",
    )
    def prep_job_dispatch(jobId: JobIdArg) -> str:
        if jobId < 1:
            raise ValueError("jobId must be a whole number of at least 1")
        return (
            f"Prepare dispatch for job {jobId}.\n"
            "1. Read the resource serviceforge://session/dispatch-brief. If the host has not attached it, say so.\n"
            f"2. Find job {jobId} in the brief for its window and current technician. If it is not in the brief "
            "(a morning job, or dropped for size), ask the dispatcher for the window and say the current "
            "technician is unknown. Never guess either.\n"
            f"3. For every technician in the brief's technicians list, call get_technician_availability for that "
            f"window with excludeJobId={jobId}. Label the job's current technician as already assigned (their slot "
            "is free only because this job is ignored). Changing the assignment is outside this prompt.\n"
            "4. If the dispatcher has not named a part, ask which one and resolve its id from "
            "serviceforge://catalog/parts. Never guess an id.\n"
            "5. Call get_part_stock. Then state the job, part id and quantity and ask the dispatcher for explicit "
            "confirmation. Call reserve_part_for_job only after they confirm.\n"
        )

    return server


def main() -> None:
    try:
        server = create_server()
    except ValueError as error:
        print(f"serviceforge-dispatch: {error}", file=sys.stderr)
        raise SystemExit(2) from None
    server.run("stdio")
