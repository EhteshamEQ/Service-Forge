package com.serviceforge.service;

import com.serviceforge.data.MockDataStore;
import com.serviceforge.dto.ReservationView;
import com.serviceforge.dto.TechnicianAvailabilityView;
import com.serviceforge.model.Job;
import com.serviceforge.model.JobStatus;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

import java.io.IOException;
import java.lang.reflect.Constructor;
import java.lang.reflect.Field;
import java.net.URISyntaxException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.time.LocalDate;
import java.time.LocalDateTime;
import java.util.List;
import java.util.Locale;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

/**
 * C1 isolation and precedence checks for Feature 2 (Parts Reservation). Pure JUnit 5, no Spring context, no mocks.
 * <ul>
 *   <li>Feature 1 dependency: the 45-minute travel buffer is untouched by Feature 2 (source scan, reflection,
 *       and an availability result that does not move when parts are reserved and released).</li>
 *   <li>AC-7: no database or external service (pom.xml, application.properties, HTTP-client use in Feature 2 sources).</li>
 *   <li>AC-6 (ordering): check precedence of PartsReservationService.reserve, asserting only unambiguous orderings.</li>
 * </ul>
 */
class Feature2IsolationTest {

    private static final String BASE = "com/serviceforge/";

    /** The Feature 2 main sources named in the plan, relative to the backend module's src/main/java. */
    private static final List<String> FEATURE2_SOURCES = List.of(
            BASE + "service/PartsReservationService.java",
            BASE + "controller/PartsReservationController.java",
            BASE + "model/Part.java",
            BASE + "model/Reservation.java",
            BASE + "model/ReservationStatus.java",
            BASE + "dto/PartView.java",
            BASE + "dto/ReservationView.java",
            BASE + "dto/CreateReservationRequest.java",
            BASE + "service/ResourceNotFoundException.java",
            BASE + "service/InvalidRequestException.java",
            BASE + "service/ReservationConflictException.java");

    private MockDataStore store;
    private PartsReservationService reservations;
    private TechnicianAvailabilityService availability;

    @BeforeEach
    void freshSeededStore() {
        store = new MockDataStore();
        store.seed();
        reservations = new PartsReservationService(store);
        availability = new TechnicianAvailabilityService(store);
    }

    // ------------------------------------------------------------------ helpers

    /** Backend module directory, derived from where this class was loaded (target/test-classes), so it works from backend/ or the repo root. */
    private static Path backendDir() {
        try {
            Path classes = Paths.get(Feature2IsolationTest.class.getProtectionDomain().getCodeSource().getLocation().toURI());
            Path candidate = classes.getParent() == null ? null : classes.getParent().getParent();
            if (candidate != null && Files.isRegularFile(candidate.resolve("pom.xml"))) {
                return candidate;
            }
        } catch (URISyntaxException | RuntimeException ignored) {
            // fall through to the working-directory candidates
        }
        for (String guess : new String[]{".", "backend"}) {
            Path p = Paths.get(guess).toAbsolutePath().normalize();
            if (Files.isRegularFile(p.resolve("pom.xml")) && Files.isDirectory(p.resolve("src/main/java"))) {
                return p;
            }
        }
        throw new IllegalStateException("Cannot locate the backend module directory");
    }

    private static String read(Path file) {
        try {
            return Files.readString(file, StandardCharsets.UTF_8);
        } catch (IOException e) {
            throw new IllegalStateException("Cannot read " + file, e);
        }
    }

    private static String readFeature2Source(String relative) {
        Path file = backendDir().resolve("src/main/java").resolve(relative);
        assertTrue(Files.isRegularFile(file), "Feature 2 source must exist: " + file);
        return read(file);
    }

    private void setJobStatus(long jobId, JobStatus status) {
        Job job = store.getAllJobs().stream().filter(j -> j.getId() == jobId).findFirst().orElseThrow();
        job.setStatus(status);
    }

    /** All Feature 2 facts: parts (on hand and available) and the reservations of seeded jobs 1-3. */
    private String feature2Snapshot() {
        StringBuilder sb = new StringBuilder(reservations.listParts().toString());
        for (long jobId = 1; jobId <= 3; jobId++) {
            sb.append('|').append(reservations.listReservationsForJob(jobId));
        }
        return sb.toString();
    }

    // ------------------------------------------------------------------ Feature 1 dependency: 45-minute buffer untouched

    @Test
    void dependency_feature2SourcesNeverReferenceTheTravelBufferOrFeature1AvailabilityService() {
        List<String> forbidden = List.of("TRAVEL_BUFFER", "TechnicianAvailabilityService", "bufferMinutes");
        for (String source : FEATURE2_SOURCES) {
            String text = readFeature2Source(source);
            for (String token : forbidden) {
                assertFalse(text.contains(token), source + " must not contain '" + token + "' (Feature 2 never reads the 45-minute buffer)");
            }
        }
    }

    @Test
    void dependency_partsReservationServiceHasNoTechnicianAvailabilityServiceFieldOrConstructorParameter() {
        for (Field field : PartsReservationService.class.getDeclaredFields()) {
            assertFalse(TechnicianAvailabilityService.class.isAssignableFrom(field.getType()),
                    "field " + field.getName() + " must not be a TechnicianAvailabilityService");
        }
        for (Constructor<?> constructor : PartsReservationService.class.getDeclaredConstructors()) {
            for (Class<?> parameterType : constructor.getParameterTypes()) {
                assertFalse(TechnicianAvailabilityService.class.isAssignableFrom(parameterType),
                        "constructor parameter " + parameterType.getSimpleName() + " must not be a TechnicianAvailabilityService");
            }
        }
    }

    @Test
    void dependency_technicianAvailabilityIsIdenticalBeforeAndAfterReserveAndRelease() {
        LocalDate today = LocalDate.now();
        // Window overlapping seeded job 1 (09:00-11:00, technician 1), and a free window late in the day.
        LocalDateTime busyStart = today.atTime(10, 0);
        LocalDateTime busyEnd = today.atTime(10, 30);
        LocalDateTime freeStart = today.atTime(18, 0);
        LocalDateTime freeEnd = today.atTime(19, 0);

        TechnicianAvailabilityView busyBefore = availability.checkAvailability(1L, busyStart, busyEnd, null);
        TechnicianAvailabilityView freeBefore = availability.checkAvailability(1L, freeStart, freeEnd, null);
        TechnicianAvailabilityView otherBefore = availability.checkAvailability(2L, busyStart, busyEnd, null);
        // Sanity: the windows really exercise both outcomes, and the view carries the Feature 1 buffer.
        assertFalse(busyBefore.available());
        assertEquals(1L, busyBefore.conflictingJobId());
        assertTrue(freeBefore.available());
        assertEquals(45, busyBefore.bufferMinutes());

        ReservationView created = reservations.reserve(1L, 2L, 3);
        assertEquals(busyBefore, availability.checkAvailability(1L, busyStart, busyEnd, null), "reserve must not change availability");
        assertEquals(freeBefore, availability.checkAvailability(1L, freeStart, freeEnd, null), "reserve must not change availability");
        assertEquals(otherBefore, availability.checkAvailability(2L, busyStart, busyEnd, null), "reserve must not change availability");

        reservations.release(created.id());
        TechnicianAvailabilityView busyAfter = availability.checkAvailability(1L, busyStart, busyEnd, null);
        TechnicianAvailabilityView freeAfter = availability.checkAvailability(1L, freeStart, freeEnd, null);
        TechnicianAvailabilityView otherAfter = availability.checkAvailability(2L, busyStart, busyEnd, null);
        assertEquals(busyBefore, busyAfter, "release must not change availability");
        assertEquals(freeBefore, freeAfter, "release must not change availability");
        assertEquals(otherBefore, otherAfter, "release must not change availability");
        assertEquals(busyBefore.technicianId(), busyAfter.technicianId());
        assertEquals(busyBefore.available(), busyAfter.available());
        assertEquals(busyBefore.bufferMinutes(), busyAfter.bufferMinutes());
        assertEquals(busyBefore.conflictingJobId(), busyAfter.conflictingJobId());
    }

    // ------------------------------------------------------------------ AC-7: in-memory only

    @Test
    void ac7_pomHasNoDatabaseOrMessagingDependency() {
        String pom = read(backendDir().resolve("pom.xml")).toLowerCase(Locale.ROOT);
        for (String banned : List.of("jdbc", "jpa", "hibernate", "h2", "mongodb", "redis", "kafka")) {
            assertFalse(pom.contains(banned), "pom.xml must not mention '" + banned + "' (AC-7: no database or external service)");
        }
    }

    @Test
    void ac7_applicationPropertiesHasNoDatasourceConfiguration() {
        Path properties = backendDir().resolve("src/main/resources/application.properties");
        assertTrue(Files.isRegularFile(properties), "application.properties must exist: " + properties);
        String text = read(properties).toLowerCase(Locale.ROOT);
        assertFalse(text.contains("spring.datasource"), "application.properties must not configure a datasource (AC-7)");
    }

    @Test
    void ac7_feature2SourcesUseNoHttpClient() {
        List<String> forbidden = List.of("java.net.http", "RestTemplate", "WebClient", "HttpURLConnection");
        for (String source : FEATURE2_SOURCES) {
            String text = readFeature2Source(source);
            for (String token : forbidden) {
                assertFalse(text.contains(token), source + " must not use '" + token + "' (AC-7: no external inventory service)");
            }
        }
    }

    @Test
    void ac7_dataIsSeededInMemoryAtStartupWithNoReservations() {
        assertEquals(4, reservations.listParts().size());
        for (long jobId = 1; jobId <= 3; jobId++) {
            assertTrue(reservations.listReservationsForJob(jobId).isEmpty(), "no seeded reservations for job " + jobId);
        }
    }

    // ------------------------------------------------------------------ AC-6 (ordering): check precedence, unambiguous pairs only

    @Test
    void ac6_ordering_invalidQuantityBeatsUnknownIds() {
        String before = feature2Snapshot();
        assertThrows(InvalidRequestException.class, () -> reservations.reserve(999L, 999L, 0));
        assertThrows(InvalidRequestException.class, () -> reservations.reserve(1L, 999L, -1));
        assertThrows(InvalidRequestException.class, () -> reservations.reserve(999L, 1L, 0));
        assertEquals(before, feature2Snapshot(), "a refused request changes nothing");
    }

    @Test
    void ac6_ordering_unknownPartBeatsJobNotBooked() {
        setJobStatus(1L, JobStatus.CANCELLED);
        String before = feature2Snapshot();
        assertThrows(ResourceNotFoundException.class, () -> reservations.reserve(1L, 999L, 1));
        assertEquals(before, feature2Snapshot(), "a refused request changes nothing");
    }

    @Test
    void ac6_ordering_unknownJobBeatsUnknownPartOrAnyStockCheck() {
        String before = feature2Snapshot();
        // Known part with ample stock, unknown job: not found (not a conflict).
        assertThrows(ResourceNotFoundException.class, () -> reservations.reserve(999L, 2L, 1));
        // Known part with insufficient stock, unknown job: still not found, never the stock conflict.
        assertThrows(ResourceNotFoundException.class, () -> reservations.reserve(999L, 4L, 5));
        assertEquals(before, feature2Snapshot(), "a refused request changes nothing");
    }

    @Test
    void ac6_ordering_jobNotBookedBeatsInsufficientStock() {
        setJobStatus(1L, JobStatus.CANCELLED);
        String before = feature2Snapshot();
        // Part 4 has a single unit; ask for 5 so the stock check would also fail.
        ReservationConflictException notBooked =
                assertThrows(ReservationConflictException.class, () -> reservations.reserve(1L, 4L, 5));
        assertTrue(notBooked.getMessage().toLowerCase(Locale.ROOT).contains("not booked"),
                "the refusal must be the not-booked case, not the stock case: " + notBooked.getMessage());
        assertFalse(notBooked.getMessage().toLowerCase(Locale.ROOT).contains("available"),
                "the refusal must not be the insufficient-stock message: " + notBooked.getMessage());
        assertEquals(before, feature2Snapshot(), "a refused request changes nothing");
        assertEquals(1, reservations.getPart(4L).available(), "availability is untouched");
    }

    @Test
    void ac6_ordering_insufficientStockIsTheLastCheckForABookedJob() {
        String before = feature2Snapshot();
        ReservationConflictException stock =
                assertThrows(ReservationConflictException.class, () -> reservations.reserve(1L, 4L, 2));
        assertFalse(stock.getMessage().toLowerCase(Locale.ROOT).contains("not booked"),
                "a booked job with too little stock gets the stock conflict: " + stock.getMessage());
        assertEquals(before, feature2Snapshot(), "a refused request changes nothing");
    }

    @Test
    void ac6_ordering_bothJobAndPartUnknownIsNotFoundWithoutPinningTheMessage() {
        String before = feature2Snapshot();
        // pipeline/decisions/feature-2-decisions.md records an open item on which message wins; only the type is asserted.
        assertThrows(ResourceNotFoundException.class, () -> reservations.reserve(999L, 999L, 1));
        assertEquals(before, feature2Snapshot(), "a refused request changes nothing");
    }
}
