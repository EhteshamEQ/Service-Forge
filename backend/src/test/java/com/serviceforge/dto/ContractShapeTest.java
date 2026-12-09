package com.serviceforge.dto;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.SerializationFeature;
import com.fasterxml.jackson.datatype.jsr310.JavaTimeModule;
import com.serviceforge.data.MockDataStore;
import com.serviceforge.service.PartsReservationService;
import com.serviceforge.service.TechnicianAvailabilityService;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

import java.time.LocalDate;
import java.util.ArrayList;
import java.util.List;
import java.util.Set;
import java.util.TreeSet;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

/**
 * C1 Java-to-Python contract: the JSON the MCP client (tools/serviceforge_dispatch_mcp: server.py, models.py)
 * consumes. Plain Jackson (no Spring context) serialises real instances built by the real service and store;
 * the exact set of field names is asserted so an added, renamed or dropped field is caught here, not at runtime
 * in the MCP server.
 */
class ContractShapeTest {

    private static final String ISO_LOCAL_DATE_TIME = "^\\d{4}-\\d{2}-\\d{2}T\\d{2}:\\d{2}(:\\d{2}(\\.\\d{1,9})?)?$";

    private ObjectMapper mapper;
    private MockDataStore store;
    private PartsReservationService parts;
    private TechnicianAvailabilityService availability;

    @BeforeEach
    void setUp() {
        mapper = new ObjectMapper()
                .registerModule(new JavaTimeModule())
                .disable(SerializationFeature.WRITE_DATES_AS_TIMESTAMPS);
        store = new MockDataStore();
        store.seed();
        parts = new PartsReservationService(store);
        availability = new TechnicianAvailabilityService(store);
    }

    private JsonNode json(Object value) throws Exception {
        return mapper.readTree(mapper.writeValueAsString(value));
    }

    private static Set<String> fieldNames(JsonNode node) {
        Set<String> names = new TreeSet<>();
        node.fieldNames().forEachRemaining(names::add);
        return names;
    }

    private static Set<String> expected(String... names) {
        return new TreeSet<>(List.of(names));
    }

    // ------------------------------------------------------------------ PartView

    @Test
    void contract_partViewHasExactlyIdNameOnHandAvailableWithExpectedTypes() throws Exception {
        parts.reserve(1L, 2L, 3);
        JsonNode node = json(parts.getPart(2L));

        assertEquals(expected("id", "name", "onHand", "available"), fieldNames(node));
        assertTrue(node.get("id").isIntegralNumber());
        assertTrue(node.get("name").isTextual());
        assertTrue(node.get("onHand").isIntegralNumber());
        assertTrue(node.get("available").isIntegralNumber());
        assertEquals(2, node.get("id").asInt());
        assertEquals(25, node.get("onHand").asInt());
        assertEquals(22, node.get("available").asInt());
    }

    @Test
    void contract_partListIsAJsonArrayOfPartViews() throws Exception {
        JsonNode node = json(parts.listParts());

        assertTrue(node.isArray());
        assertEquals(4, node.size());
        for (JsonNode element : node) {
            assertEquals(expected("id", "name", "onHand", "available"), fieldNames(element));
        }
    }

    // ------------------------------------------------------------------ ReservationView

    @Test
    void contract_reservationViewHasExactlyTheSevenFieldsWithExpectedTypes() throws Exception {
        ReservationView created = parts.reserve(1L, 2L, 3);
        JsonNode node = json(created);

        assertEquals(expected("id", "jobId", "partId", "partName", "quantity", "status", "createdAt"), fieldNames(node));
        assertTrue(node.get("id").isIntegralNumber());
        assertTrue(node.get("jobId").isIntegralNumber());
        assertTrue(node.get("partId").isIntegralNumber());
        assertTrue(node.get("partName").isTextual());
        assertTrue(node.get("quantity").isIntegralNumber());
        assertTrue(node.get("status").isTextual());
        assertTrue(node.get("createdAt").isTextual(), "createdAt must be an ISO string, not a numeric timestamp or array");
        assertTrue(node.get("createdAt").asText().matches(ISO_LOCAL_DATE_TIME),
                "createdAt is not an ISO local date-time: " + node.get("createdAt").asText());
        assertEquals(1, node.get("jobId").asInt());
        assertEquals(2, node.get("partId").asInt());
        assertEquals(3, node.get("quantity").asInt());
        assertEquals("ACTIVE", node.get("status").asText());
    }

    @Test
    void contract_reservationStatusIsActiveThenReleasedAndNothingElse() throws Exception {
        ReservationView created = parts.reserve(1L, 2L, 1);
        String active = json(created).get("status").asText();
        String released = json(parts.release(created.id())).get("status").asText();

        assertEquals("ACTIVE", active);
        assertEquals("RELEASED", released);
        assertTrue(Set.of("ACTIVE", "RELEASED").contains(active));
        assertTrue(Set.of("ACTIVE", "RELEASED").contains(released));
    }

    @Test
    void contract_reservationListIsAJsonArrayOfReservationViews() throws Exception {
        parts.reserve(1L, 1L, 1);
        parts.reserve(1L, 2L, 2);
        JsonNode node = json(parts.listReservationsForJob(1L));

        assertTrue(node.isArray());
        assertEquals(2, node.size());
        List<String> createdAts = new ArrayList<>();
        for (JsonNode element : node) {
            assertEquals(expected("id", "jobId", "partId", "partName", "quantity", "status", "createdAt"), fieldNames(element));
            createdAts.add(element.get("createdAt").asText());
        }
        for (String createdAt : createdAts) {
            assertTrue(createdAt.matches(ISO_LOCAL_DATE_TIME), "createdAt is not an ISO local date-time: " + createdAt);
        }
    }

    // ------------------------------------------------------------------ ApiError

    @Test
    void contract_apiErrorHasExactlyMessage() throws Exception {
        JsonNode node = json(new ApiError("No part with id 999"));

        assertEquals(expected("message"), fieldNames(node));
        assertTrue(node.get("message").isTextual());
        assertEquals("No part with id 999", node.get("message").asText());
    }

    // ------------------------------------------------------------------ TechnicianAvailabilityView (Feature 1, consumed by get_technician_availability)

    @Test
    void contract_technicianAvailabilityViewHasExactlyTheFourFieldsWithExpectedTypes() throws Exception {
        LocalDate today = LocalDate.now();
        TechnicianAvailabilityView conflict =
                availability.checkAvailability(1L, today.atTime(10, 0), today.atTime(10, 30), null);
        JsonNode node = json(conflict);

        assertEquals(expected("technicianId", "available", "bufferMinutes", "conflictingJobId"), fieldNames(node));
        assertTrue(node.get("technicianId").isIntegralNumber());
        assertTrue(node.get("available").isBoolean());
        assertTrue(node.get("bufferMinutes").isIntegralNumber());
        assertTrue(node.get("conflictingJobId").isIntegralNumber());
        assertEquals(false, node.get("available").asBoolean());
        assertEquals(45, node.get("bufferMinutes").asInt());
        assertEquals(1, node.get("conflictingJobId").asInt());
    }

    @Test
    void contract_technicianAvailabilityViewKeepsConflictingJobIdAsExplicitNullWhenFree() throws Exception {
        LocalDate today = LocalDate.now();
        TechnicianAvailabilityView free =
                availability.checkAvailability(1L, today.atTime(18, 0), today.atTime(19, 0), null);
        JsonNode node = json(free);

        assertEquals(expected("technicianId", "available", "bufferMinutes", "conflictingJobId"), fieldNames(node),
                "conflictingJobId must stay present (as null) so the Python model never sees a missing key");
        assertTrue(node.get("conflictingJobId").isNull());
        assertEquals(true, node.get("available").asBoolean());
    }
}
