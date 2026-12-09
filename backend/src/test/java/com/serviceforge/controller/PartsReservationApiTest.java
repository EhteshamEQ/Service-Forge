package com.serviceforge.controller;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.serviceforge.data.MockDataStore;
import com.serviceforge.model.Job;
import com.serviceforge.model.JobStatus;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.http.MediaType;
import org.springframework.test.annotation.DirtiesContext;
import org.springframework.test.context.TestPropertySource;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.MvcResult;
import org.springframework.test.web.servlet.request.MockHttpServletRequestBuilder;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;

/**
 * Tester-stage verification of Feature 2 (Parts Reservation) against the spec's acceptance criteria
 * (AC) and the ADR "Required tests" list. Each test method names the AC / edge case it covers.
 *
 * The test-only property below gives this class its own Spring context cache key, and the context is
 * discarded after every test method, so each test starts from the seeded state and cannot disturb the
 * developer's PartsReservationSmokeTest context.
 *
 * Seed data relied on: parts 1..4 on hand 10/25/5/1; jobs 1..3 SCHEDULED; no reservations.
 */
@SpringBootTest
@AutoConfigureMockMvc
@TestPropertySource(properties = "feature2.verification.isolated=true")
@DirtiesContext(classMode = DirtiesContext.ClassMode.AFTER_EACH_TEST_METHOD)
class PartsReservationApiTest {

    @Autowired
    private MockMvc mvc;
    @Autowired
    private MockDataStore store;
    @Autowired
    private ObjectMapper mapper;

    // ------------------------------------------------------------------ helpers

    private MvcResult call(MockHttpServletRequestBuilder request) throws Exception {
        return mvc.perform(request).andReturn();
    }

    private MvcResult reserve(String jobId, String body) throws Exception {
        return call(post("/api/jobs/" + jobId + "/reservations")
                .contentType(MediaType.APPLICATION_JSON).content(body));
    }

    private MvcResult reserve(long jobId, long partId, int quantity) throws Exception {
        return reserve(String.valueOf(jobId), "{\"partId\":" + partId + ",\"quantity\":" + quantity + "}");
    }

    private JsonNode json(MvcResult result) throws Exception {
        return mapper.readTree(result.getResponse().getContentAsString());
    }

    private int available(long partId) throws Exception {
        MvcResult r = call(get("/api/parts/" + partId));
        assertEquals(200, r.getResponse().getStatus(), "GET /api/parts/" + partId);
        return json(r).get("available").asInt();
    }

    private int onHand(long partId) throws Exception {
        return json(call(get("/api/parts/" + partId))).get("onHand").asInt();
    }

    private JsonNode reservationsOf(long jobId) throws Exception {
        MvcResult r = call(get("/api/jobs/" + jobId + "/reservations"));
        assertEquals(200, r.getResponse().getStatus(), "GET /api/jobs/" + jobId + "/reservations");
        return json(r);
    }

    private MvcResult release(String reservationId) throws Exception {
        return call(post("/api/reservations/" + reservationId + "/release"));
    }

    /** Whole observable Feature 2 state as one string: every part, and reservations of seeded jobs 1-3. */
    private String snapshot() throws Exception {
        StringBuilder sb = new StringBuilder();
        sb.append(call(get("/api/parts")).getResponse().getContentAsString());
        for (long jobId = 1; jobId <= 3; jobId++) {
            sb.append('|').append(call(get("/api/jobs/" + jobId + "/reservations")).getResponse().getContentAsString());
        }
        return sb.toString();
    }

    private Job storedJob(long id) {
        return store.getAllJobs().stream().filter(j -> j.getId() == id).findFirst().orElseThrow();
    }

    /** Runs every labelled request body against a job and part and records mismatches instead of stopping. */
    private void expectStatusForBodies(Map<String, String> bodiesByLabel, int expectedStatus, List<String> failures)
            throws Exception {
        for (Map.Entry<String, String> entry : bodiesByLabel.entrySet()) {
            String before = snapshot();
            MvcResult r = reserve("1", entry.getValue());
            int actual = r.getResponse().getStatus();
            if (actual != expectedStatus) {
                failures.add("[" + entry.getKey() + "] body=" + entry.getValue() + " expected " + expectedStatus
                        + " but got " + actual + " " + r.getResponse().getContentAsString());
            }
            if (!before.equals(snapshot())) {
                failures.add("[" + entry.getKey() + "] body=" + entry.getValue() + " changed state");
            }
        }
    }

    // ------------------------------------------------------------------ AC 7

    @Test
    void ac7_seededInMemoryStateIsAvailableAtStartup() throws Exception {
        JsonNode parts = json(call(get("/api/parts")));
        assertEquals(4, parts.size());
        for (JsonNode p : parts) {
            assertEquals(p.get("onHand").asInt(), p.get("available").asInt(), "no reservations at startup");
        }
        assertEquals(10, onHand(1));
        assertEquals(25, onHand(2));
        assertEquals(5, onHand(3));
        assertEquals(1, onHand(4));
        assertEquals(0, reservationsOf(1).size());
    }

    // ------------------------------------------------------------------ AC 1

    @Test
    void ac1_availableIsOnHandMinusActiveReservationsAndOnHandNeverChanges() throws Exception {
        assertEquals(201, reserve(1, 2, 3).getResponse().getStatus());
        assertEquals(201, reserve(2, 2, 2).getResponse().getStatus());
        assertEquals(25, onHand(2));
        assertEquals(20, available(2));

        String firstId = reservationsOf(1).get(0).get("id").asText();
        assertEquals(200, release(firstId).getResponse().getStatus());
        assertEquals(25, onHand(2), "on-hand is not changed by release");
        assertEquals(23, available(2), "only the still-active quantity (2) is subtracted");
    }

    @Test
    void ac1_availabilityNeverNegativeEvenWhenOverRequested() throws Exception {
        assertEquals(409, reserve(1, 4, 2).getResponse().getStatus());
        assertEquals(409, reserve(1, 3, Integer.MAX_VALUE).getResponse().getStatus());
        assertEquals(1, available(4));
        assertEquals(5, available(3));
    }

    // ------------------------------------------------------------------ AC 2

    @Test
    void ac2_reserveCreatesActiveReservationLinkedToPartAndJobAndReducesAvailabilityExactly() throws Exception {
        MvcResult r = reserve(1, 2, 7);
        assertEquals(201, r.getResponse().getStatus());
        JsonNode body = json(r);
        assertEquals(1, body.get("jobId").asInt());
        assertEquals(2, body.get("partId").asInt());
        assertEquals(7, body.get("quantity").asInt());
        assertEquals("ACTIVE", body.get("status").asText());
        assertNotNull(body.get("id"));
        assertEquals(18, available(2));
    }

    @Test
    void ac2_reserveWorksForJobBookedThroughFeature1Endpoint() throws Exception {
        MvcResult booked = call(post("/api/jobs").contentType(MediaType.APPLICATION_JSON).content("""
                {"technicianId":3,"customerName":"New Customer",
                 "startTime":"2031-03-03T09:00:00","endTime":"2031-03-03T10:00:00"}"""));
        assertEquals(201, booked.getResponse().getStatus());
        long newJobId = json(booked).get("id").asLong();

        assertEquals(201, reserve(newJobId, 1, 4).getResponse().getStatus());
        assertEquals(6, available(1));
        assertEquals(newJobId, reservationsOf(newJobId).get(0).get("jobId").asLong());
    }

    @Test
    void edge_fullAvailabilityReserveIsAcceptedAndLeavesZero() throws Exception {
        assertEquals(201, reserve(1, 3, 5).getResponse().getStatus());
        assertEquals(0, available(3));
        assertEquals(5, onHand(3));
    }

    // ------------------------------------------------------------------ AC 3

    @Test
    void ac3_overByOneIsConflictAndChangesNothing() throws Exception {
        String before = snapshot();
        MvcResult r = reserve(1, 3, 6); // 5 available
        assertEquals(409, r.getResponse().getStatus());
        assertNotNull(json(r).get("message"), "clear error body (ApiError.message)");
        assertEquals("Only 5 of 'Digital thermostat' available; requested 6", json(r).get("message").asText(),
                "AC-3: the conflict message tells the dispatcher what is available");
        assertEquals(before, snapshot());

        // After a partial reservation, over-by-one against the remaining availability is also rejected.
        assertEquals(201, reserve(1, 3, 2).getResponse().getStatus());
        String mid = snapshot();
        assertEquals(409, reserve(2, 3, 4).getResponse().getStatus()); // 3 available
        assertEquals(mid, snapshot());
        assertEquals(3, available(3));
    }

    // ------------------------------------------------------------------ AC 4

    @Test
    void ac4_jobReservationsListShowsPartQuantityAndStatus() throws Exception {
        assertEquals(201, reserve(1, 2, 3).getResponse().getStatus());
        assertEquals(201, reserve(1, 3, 1).getResponse().getStatus());
        assertEquals(201, reserve(2, 1, 1).getResponse().getStatus());
        String firstId = reservationsOf(1).get(0).get("id").asText();
        assertEquals(200, release(firstId).getResponse().getStatus());

        JsonNode list = reservationsOf(1);
        assertEquals(2, list.size(), "only job 1's reservations, none of job 2's");
        JsonNode first = list.get(0);
        assertEquals(2, first.get("partId").asInt());
        assertEquals("Air filter 20x25", first.get("partName").asText());
        assertEquals(3, first.get("quantity").asInt());
        assertEquals("RELEASED", first.get("status").asText());
        JsonNode second = list.get(1);
        assertEquals(3, second.get("partId").asInt());
        assertEquals(1, second.get("quantity").asInt());
        assertEquals("ACTIVE", second.get("status").asText());
    }

    // ------------------------------------------------------------------ AC 5

    @Test
    void ac5_releaseMarksReleasedAndRestoresQuantityExactlyOnce() throws Exception {
        assertEquals(201, reserve(1, 2, 3).getResponse().getStatus());
        assertEquals(201, reserve(1, 2, 2).getResponse().getStatus());
        assertEquals(20, available(2));
        String firstId = reservationsOf(1).get(0).get("id").asText();

        MvcResult r = release(firstId);
        assertEquals(200, r.getResponse().getStatus());
        assertEquals("RELEASED", json(r).get("status").asText());
        assertEquals(23, available(2));
        assertEquals(25, onHand(2), "part stays in on-hand inventory");
    }

    @Test
    void ac5_repeatReleaseIs200AndDoesNotRestoreAgain() throws Exception {
        assertEquals(201, reserve(1, 2, 3).getResponse().getStatus());
        assertEquals(201, reserve(2, 2, 2).getResponse().getStatus());
        String firstId = reservationsOf(1).get(0).get("id").asText();

        assertEquals(200, release(firstId).getResponse().getStatus());
        assertEquals(23, available(2));
        String afterFirstRelease = snapshot();

        MvcResult again = release(firstId);
        assertEquals(200, again.getResponse().getStatus());
        assertEquals("RELEASED", json(again).get("status").asText());
        assertEquals(23, available(2), "second release must not restore the quantity a second time");
        assertEquals(afterFirstRelease, snapshot(), "repeat release changes no state");
        assertEquals(200, release(firstId).getResponse().getStatus());
        assertEquals(23, available(2));
    }

    @Test
    void ac5_releasedStockIsNotTransferredToAnotherJob() throws Exception {
        assertEquals(201, reserve(1, 3, 5).getResponse().getStatus());
        assertEquals(0, available(3));
        String id = reservationsOf(1).get(0).get("id").asText();
        assertEquals(200, release(id).getResponse().getStatus());

        assertEquals(5, available(3), "released stock is general availability");
        assertEquals(0, reservationsOf(2).size(), "no reservation appears for any other job automatically");
        assertEquals(0, reservationsOf(3).size());

        assertEquals(201, reserve(2, 3, 5).getResponse().getStatus(), "separate explicit reservation succeeds");
        assertEquals(0, available(3));
    }

    // ------------------------------------------------------------------ AC 6 : validation

    @Test
    void ac6_invalidQuantitiesAre400AndChangeNothing() throws Exception {
        Map<String, String> bodies = new LinkedHashMap<>();
        bodies.put("string \"2\"", "{\"partId\":2,\"quantity\":\"2\"}");
        bodies.put("1.0", "{\"partId\":2,\"quantity\":1.0}");
        bodies.put("1e0", "{\"partId\":2,\"quantity\":1e0}");
        bodies.put("1.5", "{\"partId\":2,\"quantity\":1.5}");
        bodies.put("null", "{\"partId\":2,\"quantity\":null}");
        bodies.put("missing", "{\"partId\":2}");
        bodies.put("0", "{\"partId\":2,\"quantity\":0}");
        bodies.put("-1", "{\"partId\":2,\"quantity\":-1}");
        bodies.put("2147483648", "{\"partId\":2,\"quantity\":2147483648}");
        bodies.put("true", "{\"partId\":2,\"quantity\":true}");
        bodies.put("array", "{\"partId\":2,\"quantity\":[1]}");
        bodies.put("object", "{\"partId\":2,\"quantity\":{\"v\":1}}");
        bodies.put("malformed JSON", "{not json");
        bodies.put("empty body", "");
        bodies.put("missing partId", "{\"quantity\":1}");
        bodies.put("null partId", "{\"partId\":null,\"quantity\":1}");

        List<String> failures = new ArrayList<>();
        expectStatusForBodies(bodies, 400, failures);
        assertTrue(failures.isEmpty(), "AC 6 (invalid quantity => validation error, state unchanged):\n"
                + String.join("\n", failures));
    }

    @Test
    void ac6_validIntegerQuantityOneSucceeds() throws Exception {
        assertEquals(201, reserve("1", "{\"partId\":2,\"quantity\":1}").getResponse().getStatus());
        assertEquals(24, available(2));
    }

    @Test
    void ac6_unmatchedOrMistypedBodyPartIdIs404AndChangesNothing() throws Exception {
        Map<String, String> bodies = new LinkedHashMap<>();
        bodies.put("unknown 99", "{\"partId\":99,\"quantity\":1}");
        bodies.put("\"abc\"", "{\"partId\":\"abc\",\"quantity\":1}");
        bodies.put("\"7\"", "{\"partId\":\"7\",\"quantity\":1}");
        bodies.put("1.5", "{\"partId\":1.5,\"quantity\":1}");
        bodies.put("out of long range", "{\"partId\":99999999999999999999,\"quantity\":1}");

        List<String> failures = new ArrayList<>();
        expectStatusForBodies(bodies, 404, failures);
        assertTrue(failures.isEmpty(), "AC 6 (unknown part => not found, state unchanged):\n"
                + String.join("\n", failures));
    }

    // ------------------------------------------------------------------ AC 6 : not found

    @Test
    void ac6_unknownPartJobAndReservationAre404AndDoNotAlterOtherReservationsOrParts() throws Exception {
        assertEquals(201, reserve(1, 2, 3).getResponse().getStatus());
        String before = snapshot();

        assertEquals(404, call(get("/api/parts/99")).getResponse().getStatus());
        assertEquals(404, reserve(99, 2, 1).getResponse().getStatus());
        assertEquals(404, reserve(1, 99, 1).getResponse().getStatus());
        assertEquals(404, call(get("/api/jobs/99/reservations")).getResponse().getStatus());
        assertEquals(404, release("99").getResponse().getStatus());

        MvcResult r = release("99");
        assertNotNull(json(r).get("message"), "not-found has an ApiError body");
        assertEquals(before, snapshot(), "unknown ids change no other reservation or part quantity");
        assertEquals(22, available(2));
    }

    @Test
    void ac6_nonNumericOrOutOfRangePathIdsAre404AndChangeNothing() throws Exception {
        String before = snapshot();
        String body = "{\"partId\":2,\"quantity\":1}";
        assertEquals(404, reserve("abc", body).getResponse().getStatus());
        assertEquals(404, reserve("99999999999999999999", body).getResponse().getStatus());
        assertEquals(404, call(get("/api/jobs/abc/reservations")).getResponse().getStatus());
        assertEquals(404, release("xyz").getResponse().getStatus());
        assertEquals(404, release("99999999999999999999").getResponse().getStatus());
        assertEquals(404, call(get("/api/parts/abc")).getResponse().getStatus());
        assertEquals(before, snapshot());
    }

    // ------------------------------------------------------------------ job not booked / cancel

    @Test
    void edge_reserveForJobThatIsNotBookedIs409AndChangesNothing() throws Exception {
        storedJob(2).setStatus(JobStatus.CANCELLED);   // test code only; no cancel endpoint exists
        storedJob(3).setStatus(JobStatus.COMPLETED);
        String before = snapshot();

        MvcResult cancelled = reserve(2, 2, 1);
        assertEquals(409, cancelled.getResponse().getStatus());
        assertNotNull(json(cancelled).get("message"));
        assertEquals(409, reserve(3, 2, 1).getResponse().getStatus());
        assertEquals(before, snapshot());
        assertEquals(25, available(2));
    }

    @Test
    void edge_jobCancellationDoesNotReleaseAndListAndReleaseStillWork() throws Exception {
        assertEquals(201, reserve(1, 2, 3).getResponse().getStatus());
        String reservationId = reservationsOf(1).get(0).get("id").asText();

        storedJob(1).setStatus(JobStatus.CANCELLED);

        JsonNode list = reservationsOf(1); // list allowed for a non-booked existing job (Open question 4 default)
        assertEquals("ACTIVE", list.get(0).get("status").asText(), "cancel must not release");
        assertEquals(22, available(2), "cancel must not restore stock");
        assertEquals(409, reserve(1, 2, 1).getResponse().getStatus());
        assertEquals(22, available(2));

        MvcResult r = release(reservationId); // release allowed regardless of job status
        assertEquals(200, r.getResponse().getStatus());
        assertEquals("RELEASED", json(r).get("status").asText());
        assertEquals(25, available(2));
    }

    @Test
    void edge_jobWithNullStatusIsTreatedAsNotFoundNever500() throws Exception {
        storedJob(3).setStatus(null);
        String partsBefore = call(get("/api/parts")).getResponse().getContentAsString();
        assertEquals(404, reserve(3, 2, 1).getResponse().getStatus());
        assertEquals(404, call(get("/api/jobs/3/reservations")).getResponse().getStatus());
        assertEquals(partsBefore, call(get("/api/parts")).getResponse().getContentAsString());
        assertEquals(0, reservationsOf(1).size());
    }

    // ------------------------------------------------------------------ Feature 1 isolation

    @Test
    void feature1_validFailureOnPostJobsKeepsItsExistingBodyAndIsNotShapedByFeature2Handlers() throws Exception {
        // Missing technicianId: Bean Validation failure on JobController. No @ControllerAdvice exists in the
        // repo, so Feature 1 has no custom error body for this; Feature 2's handlers must not leak into it.
        MvcResult invalid = call(post("/api/jobs").contentType(MediaType.APPLICATION_JSON).content(
                "{\"customerName\":\"X\",\"startTime\":\"2030-06-15T09:00:00\",\"endTime\":\"2030-06-15T10:00:00\"}"));
        assertEquals(400, invalid.getResponse().getStatus());
        assertEquals("", invalid.getResponse().getContentAsString(),
                "Feature 1 @Valid body must remain the framework default (empty in MockMvc), not an ApiError");

        MvcResult unreadable = call(post("/api/jobs").contentType(MediaType.APPLICATION_JSON).content("{not json"));
        assertEquals(400, unreadable.getResponse().getStatus());
        assertFalse(unreadable.getResponse().getContentAsString().contains("not valid JSON"),
                "Feature 2's HttpMessageNotReadableException handler must not apply to JobController");

        // Existing Feature 1 conflict (409 ApiError body) is also unchanged: seeded job 1 occupies 09:00-11:00.
        MvcResult conflict = call(post("/api/jobs").contentType(MediaType.APPLICATION_JSON).content(
                "{\"technicianId\":1,\"customerName\":\"X\",\"startTime\":\"%1$s\",\"endTime\":\"%2$s\"}"
                        .formatted(java.time.LocalDate.now() + "T10:00:00", java.time.LocalDate.now() + "T10:30:00")));
        assertEquals(409, conflict.getResponse().getStatus());
        assertTrue(conflict.getResponse().getContentAsString().contains("conflicting job"));
    }
}
