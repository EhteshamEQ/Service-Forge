package com.serviceforge.controller;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.serviceforge.model.Job;
import com.serviceforge.service.TechnicianAvailabilityService;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.http.MediaType;
import org.springframework.test.annotation.DirtiesContext;
import org.springframework.test.context.TestPropertySource;
import org.springframework.test.web.servlet.MockMvc;

import java.time.LocalDateTime;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.Callable;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;

/**
 * Concurrency verification for the ADR "Concurrency contract" (AC 1, AC 3, AC 5 under contention).
 *
 * Assertions are made on reserve/release responses and on final reservation state only. The concurrent
 * Feature 1 bookJob calls run purely to churn the unlocked job list; every exception they throw is
 * caught and discarded, as the ADR requires, and their outcomes are never asserted.
 */
@SpringBootTest
@AutoConfigureMockMvc
@TestPropertySource(properties = "feature2.verification.isolated=true")
@DirtiesContext(classMode = DirtiesContext.ClassMode.AFTER_EACH_TEST_METHOD)
class PartsReservationConcurrencyTest {

    private static final int RESERVE_THREADS = 50;
    private static final int BOOK_THREADS = 20;
    private static final int ROUNDS = 10;

    @Autowired
    private MockMvc mvc;
    @Autowired
    private ObjectMapper mapper;
    @Autowired
    private TechnicianAvailabilityService availabilityService;

    private JsonNode getJson(String url) throws Exception {
        return mapper.readTree(mvc.perform(get(url)).andReturn().getResponse().getContentAsString());
    }

    @Test
    void ac1_ac3_fiftyThreadsRaceForTheLastUnitWhileBookJobChurnsTheJobList() throws Exception {
        // Job created BEFORE the threads start, so the lookup is guaranteed to see it (thread-start happens-before).
        Job raceJob = availabilityService.bookJob(3L, "Race Customer",
                LocalDateTime.of(2032, 1, 1, 9, 0), LocalDateTime.of(2032, 1, 1, 10, 0));

        for (int round = 1; round <= ROUNDS; round++) {
            ExecutorService pool = Executors.newFixedThreadPool(RESERVE_THREADS + BOOK_THREADS);
            CountDownLatch ready = new CountDownLatch(RESERVE_THREADS + BOOK_THREADS);
            CountDownLatch go = new CountDownLatch(1);
            final int r = round;

            List<Future<String>> reserves = new ArrayList<>();
            for (int i = 0; i < RESERVE_THREADS; i++) {
                reserves.add(pool.submit((Callable<String>) () -> {
                    ready.countDown();
                    go.await();
                    try {
                        int status = mvc.perform(post("/api/jobs/" + raceJob.getId() + "/reservations")
                                        .contentType(MediaType.APPLICATION_JSON)
                                        .content("{\"partId\":4,\"quantity\":1}"))
                                .andReturn().getResponse().getStatus();
                        return String.valueOf(status);
                    } catch (Throwable t) {
                        return "EXC:" + t;
                    }
                }));
            }
            for (int i = 0; i < BOOK_THREADS; i++) {
                final int t = i;
                pool.submit(() -> {
                    ready.countDown();
                    try {
                        go.await();
                        for (int k = 0; k < 5; k++) {
                            // Distinct days on technician 3: genuine concurrent list additions.
                            availabilityService.bookJob(3L, "Churn " + r + "-" + t + "-" + k,
                                    LocalDateTime.of(2033, 1, 1, 9, 0).plusDays(r * 1000L + t * 10L + k),
                                    LocalDateTime.of(2033, 1, 1, 10, 0).plusDays(r * 1000L + t * 10L + k));
                        }
                    } catch (Throwable ignored) {
                        // Feature 1's unlocked path may throw; discarded by design (ADR required tests).
                    }
                });
            }
            assertTrue(ready.await(30, TimeUnit.SECONDS), "threads failed to start");
            go.countDown();

            List<String> outcomes = new ArrayList<>();
            for (Future<String> f : reserves) {
                outcomes.add(f.get(60, TimeUnit.SECONDS));
            }
            pool.shutdown();
            assertTrue(pool.awaitTermination(60, TimeUnit.SECONDS));

            long created = outcomes.stream().filter("201"::equals).count();
            long conflicts = outcomes.stream().filter("409"::equals).count();
            List<String> other = outcomes.stream().filter(s -> !s.equals("201") && !s.equals("409")).toList();
            assertEquals(1, created, "round " + round + ": exactly one 201 (AC 3, no oversell). outcomes=" + outcomes);
            assertEquals(RESERVE_THREADS - 1, conflicts, "round " + round + ": the rest are 409. outcomes=" + outcomes);
            assertTrue(other.isEmpty(), "round " + round + ": no 404/500/exception from reserve responses: " + other);

            assertEquals(0, getJson("/api/parts/4").get("available").asInt(), "round " + round + ": available 0");
            assertEquals(1, getJson("/api/parts/4").get("onHand").asInt());
            JsonNode list = getJson("/api/jobs/" + raceJob.getId() + "/reservations");
            long active = 0;
            for (JsonNode n : list) {
                if ("ACTIVE".equals(n.get("status").asText())) {
                    active++;
                }
            }
            assertEquals(1, active, "round " + round + ": exactly one ACTIVE reservation");

            // Free the unit for the next round (explicit release, as the dispatcher would).
            for (JsonNode n : list) {
                if ("ACTIVE".equals(n.get("status").asText())) {
                    assertEquals(200, mvc.perform(post("/api/reservations/" + n.get("id").asText() + "/release"))
                            .andReturn().getResponse().getStatus());
                }
            }
            assertEquals(1, getJson("/api/parts/4").get("available").asInt());
        }
    }

    @Test
    void ac5_fiftyConcurrentReleasesOfOneReservationRestoreExactlyOnce() throws Exception {
        // Two reservations of part 2: releasing only the first, 50 times concurrently, must restore only its 3 units.
        assertEquals(201, mvc.perform(post("/api/jobs/1/reservations").contentType(MediaType.APPLICATION_JSON)
                .content("{\"partId\":2,\"quantity\":3}")).andReturn().getResponse().getStatus());
        assertEquals(201, mvc.perform(post("/api/jobs/2/reservations").contentType(MediaType.APPLICATION_JSON)
                .content("{\"partId\":2,\"quantity\":2}")).andReturn().getResponse().getStatus());
        String firstId = getJson("/api/jobs/1/reservations").get(0).get("id").asText();
        assertEquals(20, getJson("/api/parts/2").get("available").asInt());

        int threads = 50;
        ExecutorService pool = Executors.newFixedThreadPool(threads);
        CountDownLatch ready = new CountDownLatch(threads);
        CountDownLatch go = new CountDownLatch(1);
        List<Future<String>> futures = new ArrayList<>();
        for (int i = 0; i < threads; i++) {
            futures.add(pool.submit((Callable<String>) () -> {
                ready.countDown();
                go.await();
                try {
                    var response = mvc.perform(post("/api/reservations/" + firstId + "/release"))
                            .andReturn().getResponse();
                    return response.getStatus() + ":" + mapper.readTree(response.getContentAsString()).get("status").asText();
                } catch (Throwable t) {
                    return "EXC:" + t;
                }
            }));
        }
        assertTrue(ready.await(30, TimeUnit.SECONDS));
        go.countDown();
        List<String> outcomes = new ArrayList<>();
        for (Future<String> f : futures) {
            outcomes.add(f.get(60, TimeUnit.SECONDS));
        }
        pool.shutdown();

        assertTrue(outcomes.stream().allMatch("200:RELEASED"::equals),
                "all 50 releases return the same status 200 / RELEASED (Open question 3 default): " + outcomes);
        assertEquals(23, getJson("/api/parts/2").get("available").asInt(),
                "restored exactly once: 25 - 2 (second reservation still active) = 23, not more");
        assertEquals("ACTIVE", getJson("/api/jobs/2/reservations").get(0).get("status").asText());
    }
}
