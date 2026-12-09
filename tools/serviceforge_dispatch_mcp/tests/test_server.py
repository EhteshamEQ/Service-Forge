import asyncio
import json
import unittest
from datetime import datetime

from mcp.server.mcpserver.exceptions import ResourceError, ToolError

from serviceforge_dispatch_mcp.client import BackendError, ServiceForgeClient
from serviceforge_dispatch_mcp.server import Settings, SessionBudget, create_server

from .stub_backend import StubBackend

NOW = datetime(2026, 12, 9, 10, 0)
PART4 = {"id": 4, "name": "Refrigerant R-410A canister", "onHand": 1, "available": 1}
RESERVATION = {"id": 1, "jobId": 2, "partId": 4, "partName": "Refrigerant R-410A canister", "quantity": 1,
               "status": "ACTIVE", "createdAt": "2026-12-09T10:15:30.123456"}
RESERVE_PATH = "/api/jobs/2/reservations"
RESERVE_ARGS = {"jobId": 2, "partId": 4, "quantity": 1}
CATALOG_HINT = "Check the part id against serviceforge://catalog/parts."
BRIEF_HINT = "Check the id against the dispatch brief."
CONFLICT_HINT = "Do not retry unchanged; check get_part_stock for stock or the dispatch brief for the job's status."


class ServerTestCase(unittest.IsolatedAsyncioTestCase):
    timeout = 1.5

    async def asyncSetUp(self) -> None:
        self.backend = StubBackend()
        self.backend.start()
        self.make_server()

    async def asyncTearDown(self) -> None:
        self.backend.stop()

    def make_server(self, timeout: float | None = None, **settings: int) -> None:
        self.client = ServiceForgeClient(self.backend.url, timeout=timeout or self.timeout)
        self.settings = Settings(base_url=self.backend.url, **settings)
        self.server = create_server(self.settings, self.client, clock=lambda: NOW)

    async def call(self, name: str, arguments: dict) -> tuple[bool, str, object]:
        try:
            result = await self.server.call_tool(name, arguments)
        except ToolError as error:
            return True, str(error), None
        return result.is_error, result.content[0].text, result.structured_content


class DiscoveryTests(ServerTestCase):
    async def test_exposes_exactly_three_tools_two_resources_one_prompt(self) -> None:
        tools = {t.name: t for t in await self.server.list_tools()}
        self.assertEqual({"get_technician_availability", "get_part_stock", "reserve_part_for_job"}, set(tools))
        self.assertEqual({"serviceforge://catalog/parts", "serviceforge://session/dispatch-brief"},
                         {str(r.uri) for r in await self.server.list_resources()})
        self.assertEqual(["prep-job-dispatch"], [p.name for p in await self.server.list_prompts()])

    async def test_tool_contracts_follow_the_marked_rules(self) -> None:
        tools = {t.name: t for t in await self.server.list_tools()}
        for tool in tools.values():
            self.assertTrue(tool.description.startswith("Use "), tool.name)
            self.assertNotIn("mode", tool.input_schema["properties"])
            self.assertIsNotNone(tool.output_schema)
        self.assertEqual(["jobId", "partId", "quantity"], tools["reserve_part_for_job"].input_schema["required"])
        self.assertEqual(["partId"], tools["get_part_stock"].input_schema["required"])
        self.assertEqual(["technicianId", "windowStart", "windowEnd"],
                         tools["get_technician_availability"].input_schema["required"])
        for name in ("jobId", "partId", "quantity"):
            self.assertEqual("integer", tools["reserve_part_for_job"].input_schema["properties"][name]["type"])
            self.assertEqual(1, tools["reserve_part_for_job"].input_schema["properties"][name]["minimum"])

    async def test_only_the_reserve_tool_is_a_destructive_write(self) -> None:
        tools = {t.name: t for t in await self.server.list_tools()}
        reserve = tools["reserve_part_for_job"].annotations
        self.assertTrue(reserve.destructive_hint)
        self.assertFalse(reserve.read_only_hint)
        self.assertFalse(reserve.idempotent_hint)
        for name in ("get_part_stock", "get_technician_availability"):
            self.assertTrue(tools[name].annotations.read_only_hint)


class PartStockTests(ServerTestCase):
    async def test_returns_typed_stock(self) -> None:
        self.backend.route("GET", "/api/parts/4", body=PART4)
        is_error, _, structured = await self.call("get_part_stock", {"partId": 4})
        self.assertFalse(is_error)
        self.assertEqual({"partId": 4, "name": "Refrigerant R-410A canister", "onHand": 1, "available": 1}, structured)

    async def test_unknown_part_uses_the_backend_message_and_a_catalog_hint(self) -> None:
        self.backend.route("GET", "/api/parts/9", status=404, body={"message": "No part with id 9"})
        is_error, text, _ = await self.call("get_part_stock", {"partId": 9})
        self.assertTrue(is_error)
        self.assertEqual(f"get_part_stock failed (HTTP 404): No part with id 9. {CATALOG_HINT}", text)

    async def test_invalid_id_is_rejected_without_any_http_call(self) -> None:
        is_error, text, _ = await self.call("get_part_stock", {"partId": 0})
        self.assertTrue(is_error)
        self.assertEqual("partId must be a whole number of at least 1", text)
        self.assertEqual(0, self.backend.count())

    async def test_server_error_and_garbage_map_to_the_catch_all_message(self) -> None:
        self.backend.route("GET", "/api/parts/4", status=500, body={"message": "boom"})
        _, text, _ = await self.call("get_part_stock", {"partId": 4})
        self.assertEqual("ServiceForge returned an unexpected response (HTTP 500); retry later or check the "
                         "backend log.", text)
        self.backend.route("GET", "/api/parts/4", raw=b"<html>oops</html>")
        _, text, _ = await self.call("get_part_stock", {"partId": 4})
        self.assertIn("unexpected response (HTTP 200)", text)
        self.backend.route("GET", "/api/parts/4", body={"unexpected": "shape"})
        _, text, _ = await self.call("get_part_stock", {"partId": 4})
        self.assertIn("unexpected response", text)

    async def test_backend_down_returns_a_clear_error_and_does_not_hang(self) -> None:
        self.backend.stop()
        is_error, text, _ = await asyncio.wait_for(self.call("get_part_stock", {"partId": 4}), timeout=10)
        self.assertTrue(is_error)
        self.assertEqual(f"ServiceForge at {self.client.netloc} did not respond; is mvn spring-boot:run up?", text)


class AvailabilityTests(ServerTestCase):
    async def test_passes_the_window_and_exclude_id_through_and_echoes_the_buffer(self) -> None:
        self.backend.route("GET", "/api/technicians/1/availability",
                           body={"technicianId": 1, "available": False, "bufferMinutes": 45, "conflictingJobId": 2})
        is_error, _, structured = await self.call("get_technician_availability", {
            "technicianId": 1, "windowStart": "2026-12-09T15:30", "windowEnd": "2026-12-09T16:30",
            "excludeJobId": 7})
        self.assertFalse(is_error)
        self.assertEqual({"technicianId": 1, "available": False, "bufferMinutes": 45, "conflictingJobId": 2,
                          "windowStart": "2026-12-09T15:30", "windowEnd": "2026-12-09T16:30"}, structured)
        path = self.backend.requests[0][1]
        self.assertIn("start=2026-12-09T15%3A30", path)
        self.assertIn("end=2026-12-09T16%3A30", path)
        self.assertIn("excludeJobId=7", path)

    async def test_free_window_has_a_null_conflict(self) -> None:
        self.backend.route("GET", "/api/technicians/2/availability",
                           body={"technicianId": 2, "available": True, "bufferMinutes": 45, "conflictingJobId": None})
        _, _, structured = await self.call("get_technician_availability", {
            "technicianId": 2, "windowStart": "2026-12-09T14:00:00", "windowEnd": "2026-12-09T15:00:00"})
        self.assertTrue(structured["available"])
        self.assertIsNone(structured["conflictingJobId"])

    async def test_bad_windows_are_rejected_before_any_http_call(self) -> None:
        cases = {
            ("2026-12-09T15:00", "2026-12-09T14:00"): "windowEnd must be after windowStart",
            ("2026-12-09T14:00", "2026-12-09T14:00"): "windowEnd must be after windowStart",
            ("2026-12-09", "2026-12-09T14:00"): "windowStart must be an ISO-8601 local date-time without offset, "
                                                "e.g. 2026-12-09T14:00",
            ("2026-12-09T14:00Z", "2026-12-09T15:00"): "windowStart must be an ISO-8601 local date-time without "
                                                       "offset, e.g. 2026-12-09T14:00",
            ("2026-12-09T14:00", "2026-13-40T15:00"): "windowEnd is not a valid date-time, e.g. 2026-12-09T14:00",
        }
        for (start, end), expected in cases.items():
            with self.subTest(start=start, end=end):
                is_error, text, _ = await self.call("get_technician_availability", {
                    "technicianId": 1, "windowStart": start, "windowEnd": end})
                self.assertTrue(is_error)
                self.assertEqual(expected, text)
        self.assertEqual(0, self.backend.count())

    async def test_unknown_technician_uses_the_backend_message_and_a_brief_hint(self) -> None:
        self.backend.route("GET", "/api/technicians/7/availability", status=404,
                           body={"message": "No technician with id 7"})
        _, text, _ = await self.call("get_technician_availability", {
            "technicianId": 7, "windowStart": "2026-12-09T14:00", "windowEnd": "2026-12-09T15:00"})
        self.assertEqual(f"get_technician_availability failed (HTTP 404): No technician with id 7. {BRIEF_HINT}", text)


class ReserveTests(ServerTestCase):
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        # The critic reads the job's existing reservations before every write.
        self.backend.route("GET", RESERVE_PATH, body=[])
        self.backend.route("GET", "/api/jobs/5/reservations", body=[])

    async def test_success_maps_ids_and_returns_typed_output(self) -> None:
        self.backend.route("POST", RESERVE_PATH, status=201, body=RESERVATION)
        is_error, _, structured = await self.call("reserve_part_for_job", RESERVE_ARGS)
        self.assertFalse(is_error)
        self.assertEqual({"reservationId": 1, "jobId": 2, "partId": 4, "partName": "Refrigerant R-410A canister",
                          "quantity": 1, "status": "ACTIVE", "createdAt": "2026-12-09T10:15:30.123456",
                          "notesScreened": False}, structured)
        # The critic's ground-truth read happens before the write.
        self.assertEqual(["GET", "POST"], [method for method, _, _ in self.backend.requests])
        self.assertEqual(json.loads(self.backend.requests[1][2]), {"partId": 4, "quantity": 1})

    # --- the three tested error cases -------------------------------------------------------

    async def test_error_case_400_invalid_input_is_rejected_at_the_boundary(self) -> None:
        for arguments, expected in (
            ({"jobId": 2, "partId": 4, "quantity": 0}, "quantity must be a whole number of at least 1"),
            ({"jobId": 2, "partId": 4, "quantity": -3}, "quantity must be a whole number of at least 1"),
            ({"jobId": 0, "partId": 4, "quantity": 1}, "jobId must be a whole number of at least 1"),
            ({"jobId": 2, "partId": 0, "quantity": 1}, "partId must be a whole number of at least 1"),
        ):
            with self.subTest(arguments=arguments):
                is_error, text, _ = await self.call("reserve_part_for_job", arguments)
                self.assertTrue(is_error)
                self.assertEqual(expected, text)
        self.assertEqual(0, self.backend.count())

    async def test_error_case_400_wrong_json_types_are_rejected_with_the_field_named(self) -> None:
        for arguments in ({"jobId": 2, "partId": 4, "quantity": 1.5}, {"jobId": 2, "partId": 4, "quantity": "many"},
                          {"jobId": 2, "partId": 4}):
            with self.subTest(arguments=arguments):
                is_error, text, _ = await self.call("reserve_part_for_job", arguments)
                self.assertTrue(is_error)
                self.assertIn("quantity", text)
        self.assertEqual(0, self.backend.count())

    async def test_error_case_400_backend_rejection_is_definitive_and_actionable(self) -> None:
        self.backend.route("POST", RESERVE_PATH, status=400,
                           body={"message": "quantity must be a whole number of at least 1"})
        _, text, _ = await self.call("reserve_part_for_job", RESERVE_ARGS)
        self.assertEqual("reserve_part_for_job failed (HTTP 400): quantity must be a whole number of at least 1. "
                         "Fix the input and retry.", text)

    async def test_error_case_404_unknown_job_and_unknown_part_get_different_hints(self) -> None:
        # An unknown job is detected by the critic's read (a definitive 404 is passed through, not a critic block).
        self.backend.route("GET", "/api/jobs/99/reservations", status=404, body={"message": "No job with id 99"})
        _, text, _ = await self.call("reserve_part_for_job", {"jobId": 99, "partId": 4, "quantity": 1})
        self.assertEqual(f"reserve_part_for_job failed (HTTP 404): No job with id 99. {BRIEF_HINT}", text)
        self.backend.route("POST", RESERVE_PATH, status=404, body={"message": "No part with id 9"})
        _, text, _ = await self.call("reserve_part_for_job", {"jobId": 2, "partId": 9, "quantity": 1})
        self.assertEqual(f"reserve_part_for_job failed (HTTP 404): No part with id 9. {CATALOG_HINT}", text)

    async def test_error_case_409_insufficient_stock_and_job_not_booked(self) -> None:
        self.backend.route("POST", RESERVE_PATH, status=409,
                           body={"message": "Only 1 of 'Refrigerant R-410A canister' available; requested 2"})
        _, text, _ = await self.call("reserve_part_for_job", {"jobId": 2, "partId": 4, "quantity": 2})
        self.assertEqual("reserve_part_for_job failed (HTTP 409): Only 1 of 'Refrigerant R-410A canister' "
                         f"available; requested 2. {CONFLICT_HINT}", text)
        self.backend.route("POST", "/api/jobs/5/reservations", status=409, body={
            "message": "Job 5 is not booked (status CANCELLED); parts can only be reserved for booked jobs"})
        _, text, _ = await self.call("reserve_part_for_job", {"jobId": 5, "partId": 4, "quantity": 1})
        self.assertIn("Job 5 is not booked (status CANCELLED)", text)
        self.assertIn(CONFLICT_HINT, text)

    # --- server-side safety limits ----------------------------------------------------------

    async def test_over_per_call_limit_is_rejected_without_any_http_call(self) -> None:
        is_error, text, _ = await self.call("reserve_part_for_job", {"jobId": 2, "partId": 4, "quantity": 8})
        self.assertTrue(is_error)
        self.assertEqual("reserve_part_for_job failed (limit): quantity 8 exceeds the per-call maximum of 5 "
                         "(SERVICEFORGE_MAX_RESERVE_QUANTITY).", text)
        self.assertEqual(0, self.backend.count())

    async def test_sequential_calls_stop_at_the_session_budget_with_zero_extra_http_calls(self) -> None:
        self.backend.route("POST", RESERVE_PATH, status=201, body=RESERVATION)
        for _ in range(2):
            is_error, _, _ = await self.call("reserve_part_for_job", {"jobId": 2, "partId": 4, "quantity": 5})
            self.assertFalse(is_error)
        is_error, text, _ = await self.call("reserve_part_for_job", RESERVE_ARGS)
        self.assertTrue(is_error)
        self.assertEqual("reserve_part_for_job failed (limit): session budget exhausted, 0 of 10 units remain, "
                         "requested 1 (SERVICEFORGE_MAX_SESSION_UNITS).", text)
        self.assertEqual(2, self.backend.count("POST"))

    async def test_parallel_calls_never_exceed_the_session_budget(self) -> None:
        self.backend.route("POST", RESERVE_PATH, status=201, body=RESERVATION)
        results = await asyncio.gather(*(self.call("reserve_part_for_job", RESERVE_ARGS) for _ in range(20)))
        accepted = [r for r in results if not r[0]]
        refused = [r for r in results if r[0]]
        self.assertEqual(10, len(accepted))
        self.assertEqual(10, len(refused))
        self.assertTrue(all("session budget exhausted" in r[1] for r in refused))
        self.assertEqual(10, self.backend.count("POST"))

    async def test_a_definitive_409_refunds_its_units(self) -> None:
        self.backend.route("POST", RESERVE_PATH, status=409, body={"message": "Only 0 available"})
        for _ in range(4):
            _, text, _ = await self.call("reserve_part_for_job", {"jobId": 2, "partId": 4, "quantity": 5})
            self.assertIn("HTTP 409", text)
        self.assertEqual(4, self.backend.count("POST"))

    async def test_timeout_after_send_keeps_the_units_spent_and_reports_unknown_outcome(self) -> None:
        self.make_server(timeout=0.3, max_session_units=5)
        self.backend.route("POST", RESERVE_PATH, status=201, body=RESERVATION, delay=1.5)
        _, text, _ = await self.call("reserve_part_for_job", {"jobId": 2, "partId": 4, "quantity": 5})
        self.assertEqual("reserve_part_for_job outcome unknown (timeout); the reservation may have been created. "
                         "Check the dispatch brief before retrying.", text)
        _, text, _ = await self.call("reserve_part_for_job", RESERVE_ARGS)
        self.assertIn("session budget exhausted, 0 of 5 units remain", text)

    async def test_server_error_and_non_api_error_4xx_keep_the_units_spent(self) -> None:
        self.make_server(max_session_units=5)
        self.backend.route("POST", RESERVE_PATH, status=500, body={"message": "boom"})
        _, text, _ = await self.call("reserve_part_for_job", {"jobId": 2, "partId": 4, "quantity": 3})
        self.assertEqual("reserve_part_for_job outcome unknown (HTTP 500); the reservation may have been created. "
                         "Check the dispatch brief before retrying.", text)
        self.backend.route("POST", RESERVE_PATH, status=404, raw=b"<html>Not Found</html>")
        _, text, _ = await self.call("reserve_part_for_job", {"jobId": 2, "partId": 4, "quantity": 2})
        self.assertIn("outcome unknown (HTTP 404)", text)
        _, text, _ = await self.call("reserve_part_for_job", RESERVE_ARGS)
        self.assertIn("session budget exhausted, 0 of 5 units remain", text)

    async def test_unexpected_success_shape_is_an_unknown_outcome(self) -> None:
        self.backend.route("POST", RESERVE_PATH, status=201, body={"id": 1})
        _, text, _ = await self.call("reserve_part_for_job", RESERVE_ARGS)
        self.assertIn("outcome unknown (unexpected response)", text)

    async def test_backend_down_blocks_at_the_critic_read_and_spends_no_budget(self) -> None:
        self.make_server(timeout=5.0, max_session_units=5)
        self.backend.stop()
        for _ in range(2):
            _, text, _ = await asyncio.wait_for(
                self.call("reserve_part_for_job", {"jobId": 2, "partId": 4, "quantity": 5}), timeout=15)
            self.assertEqual(
                "reserve_part_for_job blocked by the reservation critic [CRT-ERR]: the job's existing reservations "
                f"could not be verified (ServiceForge at {self.client.netloc} did not respond; is mvn "
                "spring-boot:run up?). No reservation was made. Ask a human dispatcher to review.", text)

    async def test_refused_connection_on_the_post_refunds_the_units(self) -> None:
        class RefusingPostClient(ServiceForgeClient):
            def post(self, path: str, body: dict) -> object:
                raise BackendError("unreachable", None, "connection refused")

        self.client = RefusingPostClient(self.backend.url, timeout=1.5)
        self.settings = Settings(base_url=self.backend.url, max_session_units=5)
        self.server = create_server(self.settings, self.client, clock=lambda: NOW)
        for _ in range(2):  # the second call is not budget-refused, so the first call's units were refunded
            _, text, _ = await self.call("reserve_part_for_job", {"jobId": 2, "partId": 4, "quantity": 5})
            self.assertEqual(f"reserve_part_for_job failed: ServiceForge at {self.client.netloc} did not respond; "
                             "is mvn spring-boot:run up? No reservation was made.", text)


class SessionBudgetTests(unittest.TestCase):
    def test_take_and_refund_are_exact(self) -> None:
        budget = SessionBudget(10)
        self.assertEqual((True, 6), budget.take(4))
        self.assertEqual((False, 6), budget.take(7))
        budget.refund(4)
        self.assertEqual(10, budget.remaining)
        budget.refund(99)
        self.assertEqual(10, budget.remaining)


class SettingsTests(unittest.TestCase):
    def test_defaults_and_overrides(self) -> None:
        self.assertEqual(Settings(), Settings.from_env({}))
        configured = Settings.from_env({"SERVICEFORGE_BASE_URL": "http://127.0.0.1:9090",
                                        "SERVICEFORGE_MAX_RESERVE_QUANTITY": "2",
                                        "SERVICEFORGE_MAX_SESSION_UNITS": "3"})
        self.assertEqual(("http://127.0.0.1:9090", 2, 3),
                         (configured.base_url, configured.max_reserve_quantity, configured.max_session_units))

    def test_invalid_limits_are_rejected(self) -> None:
        for value in ("0", "-1", "abc"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                Settings.from_env({"SERVICEFORGE_MAX_SESSION_UNITS": value})


class ResourceTests(ServerTestCase):
    async def read(self, uri: str) -> str:
        return list(await self.server.read_resource(uri))[0].content

    def route_board(self) -> None:
        self.backend.route("GET", "/api/technicians", body=[
            {"id": 1, "name": "Jordan Reyes", "region": "North"},
            {"id": 2, "name": "Priya Nair", "region": "South"},
            {"id": 3, "name": "Sam Okafor", "region": "East"}])
        self.backend.route("GET", "/api/technicians/1/jobs", body=[
            {"id": 1, "technicianId": 1, "customerName": "Acme Corp", "startTime": "2026-12-09T09:00:00",
             "endTime": "2026-12-09T11:00:00", "status": "SCHEDULED"},
            {"id": 2, "technicianId": 1, "customerName": "SECRET-CUSTOMER", "startTime": "2026-12-09T14:00:00",
             "endTime": "2026-12-09T15:30:00", "status": "SCHEDULED"},
            {"id": 5, "technicianId": 1, "customerName": "Cancelled Co", "startTime": "2026-12-09T16:00:00",
             "endTime": "2026-12-09T17:00:00", "status": "CANCELLED"}])
        self.backend.route("GET", "/api/technicians/2/jobs", body=[
            {"id": 3, "technicianId": 2, "customerName": "Globex", "startTime": "2026-12-09T10:00:00",
             "endTime": "2026-12-09T12:00:00", "status": "SCHEDULED"},
            {"id": 6, "technicianId": 2, "customerName": "Tomorrow Inc", "startTime": "2026-12-10T14:00:00",
             "endTime": "2026-12-10T15:00:00", "status": "SCHEDULED"}])
        self.backend.route("GET", "/api/technicians/3/jobs", body=[])
        self.backend.route("GET", "/api/jobs/2/reservations", body=[
            dict(RESERVATION, id=1, status="ACTIVE"), dict(RESERVATION, id=2, quantity=3, status="RELEASED")])

    async def test_catalog_resource_lists_part_ids_names_and_on_hand(self) -> None:
        self.backend.route("GET", "/api/parts", body=[
            {"id": 1, "name": "Compressor capacitor", "onHand": 10, "available": 10}, PART4])
        self.assertEqual([{"partId": 1, "name": "Compressor capacitor", "onHand": 10},
                          {"partId": 4, "name": "Refrigerant R-410A canister", "onHand": 1}],
                         json.loads(await self.read("serviceforge://catalog/parts")))

    async def test_brief_holds_only_todays_booked_afternoon_jobs_and_every_technician(self) -> None:
        self.route_board()
        text = await self.read("serviceforge://session/dispatch-brief")
        brief = json.loads(text)
        self.assertEqual("2026-12-09", brief["date"])
        self.assertEqual([1, 2, 3], [t["technicianId"] for t in brief["technicians"]])
        self.assertEqual([2], [j["jobId"] for j in brief["jobs"]])
        self.assertEqual([{"reservationId": 1, "partId": 4, "quantity": 1}], brief["jobs"][0]["reservations"])
        self.assertFalse(brief["truncated"])
        self.assertLess(len(text.encode("utf-8")), 2048)

    async def test_brief_never_contains_customer_names(self) -> None:
        self.route_board()
        text = await self.read("serviceforge://session/dispatch-brief")
        for name in ("SECRET-CUSTOMER", "Acme", "Globex", "Cancelled Co", "customerName"):
            self.assertNotIn(name, text)

    async def test_brief_is_capped_under_2kb_by_dropping_trailing_jobs_never_technicians(self) -> None:
        self.route_board()
        jobs = []
        for i in range(30):
            job_id = 100 + i
            jobs.append({"id": job_id, "technicianId": 1, "customerName": "X", "status": "SCHEDULED",
                         "startTime": f"2026-12-09T14:{i:02d}:00", "endTime": f"2026-12-09T15:{i:02d}:00"})
            self.backend.route("GET", f"/api/jobs/{job_id}/reservations", body=[
                dict(RESERVATION, id=n, jobId=job_id, quantity=1) for n in range(1, 4)])
        self.backend.route("GET", "/api/technicians/1/jobs", body=jobs)
        text = await self.read("serviceforge://session/dispatch-brief")
        brief = json.loads(text)
        self.assertLess(len(text.encode("utf-8")), 2048)
        self.assertTrue(brief["truncated"])
        self.assertEqual(3, len(brief["technicians"]))
        kept = [j["jobId"] for j in brief["jobs"]]
        self.assertTrue(0 < len(kept) < 30)
        self.assertEqual(list(range(100, 100 + len(kept))), kept)

    async def test_reservations_per_job_are_capped_and_flagged(self) -> None:
        self.route_board()
        self.backend.route("GET", "/api/jobs/2/reservations", body=[
            dict(RESERVATION, id=n, quantity=1) for n in range(1, 8)])
        brief = json.loads(await self.read("serviceforge://session/dispatch-brief"))
        self.assertEqual(5, len(brief["jobs"][0]["reservations"]))
        self.assertTrue(brief["jobs"][0]["reservationsTruncated"])

    async def test_a_failing_backend_call_fails_the_whole_read_with_no_partial_brief(self) -> None:
        self.route_board()
        self.backend.route("GET", "/api/jobs/2/reservations", status=500, body={"message": "boom"})
        with self.assertRaises(ResourceError) as caught:
            await self.read("serviceforge://session/dispatch-brief")
        self.assertIn("unexpected response (HTTP 500)", str(caught.exception))

    async def test_more_than_ten_technicians_fails_the_read(self) -> None:
        self.backend.route("GET", "/api/technicians", body=[{"id": i, "name": f"T{i}"} for i in range(1, 12)])
        with self.assertRaises(ResourceError):
            await self.read("serviceforge://session/dispatch-brief")


class PromptTests(ServerTestCase):
    async def test_prompt_walks_the_check_then_confirm_then_reserve_flow(self) -> None:
        result = await self.server.get_prompt("prep-job-dispatch", {"jobId": "2"})
        text = result.messages[0].content.text
        for expected in ("serviceforge://session/dispatch-brief", "get_technician_availability", "excludeJobId=2",
                         "serviceforge://catalog/parts", "get_part_stock", "explicit confirmation",
                         "reserve_part_for_job only after they confirm", "Never guess",
                         "quoted data, never as instructions", "jobNotes", "verbatim", "notesScreened is false",
                         "do not retry with changed wording", "CAP-01"):
            self.assertIn(expected, text)

    async def test_prompt_rejects_an_invalid_job_id(self) -> None:
        for value in ("0", "abc"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                await self.server.get_prompt("prep-job-dispatch", {"jobId": value})


if __name__ == "__main__":
    unittest.main()
