package com.serviceforge.service;

import com.serviceforge.data.MockDataStore;
import com.serviceforge.dto.PartView;
import com.serviceforge.dto.ReservationView;
import com.serviceforge.model.Job;
import com.serviceforge.model.JobStatus;
import com.serviceforge.model.ReservationStatus;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.Callable;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

/**
 * C1 service-level verification of Feature 2 (Parts Reservation). Pure JUnit 5: no Spring context, no mocks.
 * A real {@link MockDataStore} is seeded and handed to a real {@link PartsReservationService}.
 * Each test method names the acceptance criterion (AC) or edge case (EC) it covers; the HTTP twins live in
 * controller/PartsReservationApiTest.
 *
 * Seed data relied on: parts 1..4 on hand 10/25/5/1; jobs 1..3 SCHEDULED; no reservations.
 */
class PartsReservationServiceUnitTest {

    private MockDataStore store;
    private PartsReservationService service;

    @BeforeEach
    void freshSeededStore() {
        store = new MockDataStore();
        store.seed();
        service = new PartsReservationService(store);
    }

    // ------------------------------------------------------------------ helpers

    private PartView part(long id) {
        return service.getPart(id);
    }

    private void setJobStatus(long jobId, JobStatus status) {
        Job job = store.getAllJobs().stream().filter(j -> j.getId() == jobId).findFirst().orElseThrow();
        job.setStatus(status);
    }

    /** Every observable Feature 2 fact: all parts (on hand and available) and the reservations of seeded jobs 1-3. */
    private String snapshot() {
        StringBuilder sb = new StringBuilder(service.listParts().toString());
        for (long jobId = 1; jobId <= 3; jobId++) {
            sb.append('|').append(service.listReservationsForJob(jobId));
        }
        return sb.toString();
    }

    // ------------------------------------------------------------------ AC-1

    @Test
    void ac1_availableIsOnHandMinusActiveReservationsOnHandNeverChangesAndNeverNegative() {
        assertEquals(25, part(2).available());
        service.reserve(1L, 2L, 3);
        ReservationView second = service.reserve(2L, 2L, 2);
        assertEquals(25, part(2).onHand());
        assertEquals(20, part(2).available());

        service.release(second.id());
        assertEquals(25, part(2).onHand(), "on hand is never changed by reserve or release");
        assertEquals(22, part(2).available(), "only the still-active quantity (3) is subtracted");

        // Refused over-asks cannot push availability below zero.
        assertThrows(ReservationConflictException.class, () -> service.reserve(1L, 4L, 2));
        assertThrows(ReservationConflictException.class, () -> service.reserve(1L, 3L, Integer.MAX_VALUE));
        for (PartView p : service.listParts()) {
            assertTrue(p.available() >= 0, "available never negative: " + p);
            assertTrue(p.available() <= p.onHand(), "available never exceeds on hand: " + p);
        }
    }

    // ------------------------------------------------------------------ AC-2

    @Test
    void ac2_reserveCreatesActiveReservationLinkedToPartAndJobAndDropsAvailabilityByExactlyTheQuantity() {
        ReservationView view = service.reserve(1L, 2L, 7);
        assertNotNull(view.id());
        assertEquals(1L, view.jobId());
        assertEquals(2L, view.partId());
        assertEquals("Air filter 20x25", view.partName());
        assertEquals(7, view.quantity());
        assertEquals(ReservationStatus.ACTIVE, view.status());
        assertNotNull(view.createdAt());

        assertEquals(18, part(2).available());
        assertEquals(25, part(2).onHand());
        assertEquals(List.of(view), service.listReservationsForJob(1L), "AC-4 listing shows the same reservation");
        assertEquals(List.of(), service.listReservationsForJob(2L), "no reservation appears for another job");
        assertEquals(10, part(1).available(), "other parts are untouched");
    }

    // ------------------------------------------------------------------ AC-3 / EC-2

    @Test
    void ac3_ec2_overAvailabilityByOneIsConflictNoReservationAndNoInventoryChange() {
        String before = snapshot();
        assertThrows(ReservationConflictException.class, () -> service.reserve(1L, 3L, 6)); // 5 available
        assertEquals(before, snapshot());
        assertEquals(List.of(), service.listReservationsForJob(1L));

        // Over by one against what is left after a partial reservation is refused too.
        service.reserve(1L, 3L, 2);
        String mid = snapshot();
        ReservationConflictException conflict =
                assertThrows(ReservationConflictException.class, () -> service.reserve(2L, 3L, 4)); // 3 available
        assertEquals("Only 3 of 'Digital thermostat' available; requested 4", conflict.getMessage(),
                "AC-3: the conflict message tells the dispatcher what is available");
        assertEquals(mid, snapshot());
        assertEquals(3, part(3).available());
    }

    @Test
    void ac3_lastUnitRaceAtServiceLevelExactlyOneSucceedsAndTheRestConflict() throws Exception {
        final int threads = 32;
        ExecutorService pool = Executors.newFixedThreadPool(threads);
        CountDownLatch ready = new CountDownLatch(threads);
        CountDownLatch go = new CountDownLatch(1);
        List<Future<String>> outcomes = new ArrayList<>();
        try {
            for (int i = 0; i < threads; i++) {
                final long jobId = 1 + (i % 3);
                Callable<String> task = () -> {
                    ready.countDown();
                    go.await();
                    try {
                        service.reserve(jobId, 4L, 1);
                        return "OK";
                    } catch (ReservationConflictException e) {
                        return "CONFLICT";
                    } catch (RuntimeException e) {
                        return "UNEXPECTED " + e;
                    }
                };
                outcomes.add(pool.submit(task));
            }
            assertTrue(ready.await(30, TimeUnit.SECONDS), "all workers started");
            go.countDown();

            int ok = 0;
            int conflict = 0;
            for (Future<String> outcome : outcomes) {
                String result = outcome.get(30, TimeUnit.SECONDS);
                if (result.equals("OK")) {
                    ok++;
                } else if (result.equals("CONFLICT")) {
                    conflict++;
                } else {
                    throw new AssertionError("only OK or CONFLICT allowed, got " + result);
                }
            }
            assertEquals(1, ok, "exactly one reservation wins the last unit");
            assertEquals(threads - 1, conflict);
        } finally {
            pool.shutdownNow();
        }
        assertEquals(0, part(4).available());
        assertEquals(1, part(4).onHand());
        int total = 0;
        for (long jobId = 1; jobId <= 3; jobId++) {
            total += service.listReservationsForJob(jobId).size();
        }
        assertEquals(1, total, "exactly one stored reservation, no oversell");
    }

    // ------------------------------------------------------------------ EC-3

    @Test
    void ec3_reservingExactlyTheFullAvailabilityIsAllowedAndLeavesZero() {
        ReservationView view = service.reserve(1L, 3L, 5);
        assertEquals(ReservationStatus.ACTIVE, view.status());
        assertEquals(0, part(3).available());
        assertEquals(5, part(3).onHand());
        assertThrows(ReservationConflictException.class, () -> service.reserve(2L, 3L, 1), "nothing left");
        assertEquals(0, part(3).available());
    }

    // ------------------------------------------------------------------ AC-5 / EC-5

    @Test
    void ac5_ec5_releaseRestoresExactlyOnceAndRepeatReleaseChangesNothing() {
        ReservationView first = service.reserve(1L, 2L, 3);
        service.reserve(2L, 2L, 2);
        assertEquals(20, part(2).available());

        ReservationView released = service.release(first.id());
        assertEquals(ReservationStatus.RELEASED, released.status());
        assertEquals(first.id(), released.id());
        assertEquals(23, part(2).available());
        assertEquals(25, part(2).onHand());
        String afterFirstRelease = snapshot();

        ReservationView again = service.release(first.id());
        assertEquals(ReservationStatus.RELEASED, again.status());
        assertEquals(23, part(2).available(), "second release must not restore the quantity a second time");
        service.release(first.id());
        assertEquals(23, part(2).available());
        assertEquals(afterFirstRelease, snapshot(), "repeat release changes no state");
    }

    @Test
    void ac5_releaseDoesNotTransferStockToAnyJob() {
        ReservationView held = service.reserve(1L, 3L, 5);
        service.release(held.id());
        assertEquals(5, part(3).available(), "released stock is general availability");
        assertEquals(ReservationStatus.RELEASED, service.listReservationsForJob(1L).get(0).status());
        assertEquals(List.of(), service.listReservationsForJob(2L), "no automatic reservation for another job");
        assertEquals(List.of(), service.listReservationsForJob(3L));
    }

    // ------------------------------------------------------------------ AC-6 / EC-1: validation

    @Test
    void ac6_ec1_invalidQuantityIsAValidationErrorAndChangesNothing() {
        String before = snapshot();
        for (int quantity : new int[]{0, -1, Integer.MIN_VALUE}) {
            assertThrows(InvalidRequestException.class, () -> service.reserve(1L, 2L, quantity),
                    "quantity " + quantity);
            assertEquals(before, snapshot(), "state unchanged after quantity " + quantity);
        }
        assertEquals(25, part(2).available());
        assertEquals(1, service.reserve(1L, 2L, 1).quantity(), "the smallest valid quantity is accepted");
    }

    // ------------------------------------------------------------------ AC-6 / EC-7: not found

    @Test
    void ac6_ec7_unknownPartJobAndReservationAreNotFoundAndAlterNothingElse() {
        ReservationView existing = service.reserve(1L, 2L, 3);
        String before = snapshot();

        assertThrows(ResourceNotFoundException.class, () -> service.getPart(99L));
        assertThrows(ResourceNotFoundException.class, () -> service.reserve(99L, 2L, 1));
        assertThrows(ResourceNotFoundException.class, () -> service.reserve(1L, 99L, 1));
        assertThrows(ResourceNotFoundException.class, () -> service.listReservationsForJob(99L));
        assertThrows(ResourceNotFoundException.class, () -> service.release(99L));
        assertThrows(ResourceNotFoundException.class, () -> service.reserve(null, 2L, 1));
        assertThrows(ResourceNotFoundException.class, () -> service.reserve(1L, null, 1));
        assertThrows(ResourceNotFoundException.class, () -> service.release(null));

        assertEquals(before, snapshot(), "unknown ids change no reservation or part quantity");
        assertEquals(22, part(2).available());
        assertEquals(ReservationStatus.ACTIVE, service.listReservationsForJob(1L).get(0).status());
        assertEquals(existing, service.listReservationsForJob(1L).get(0));
    }

    // ------------------------------------------------------------------ EC-4: job not booked

    @Test
    void ec4_jobThatIsNotBookedOrDoesNotExistIsRejectedAndChangesNothing() {
        setJobStatus(2L, JobStatus.CANCELLED);
        setJobStatus(3L, JobStatus.COMPLETED);
        String before = snapshot();

        ReservationConflictException cancelled =
                assertThrows(ReservationConflictException.class, () -> service.reserve(2L, 2L, 1));
        assertTrue(cancelled.getMessage().contains("not booked"), cancelled.getMessage());
        assertThrows(ReservationConflictException.class, () -> service.reserve(3L, 2L, 1));
        assertThrows(ResourceNotFoundException.class, () -> service.reserve(99L, 2L, 1));
        assertEquals(before, snapshot());
        assertEquals(25, part(2).available());

        // A job whose status slot is null reads as not found, never as an error of another kind.
        setJobStatus(1L, null);
        assertThrows(ResourceNotFoundException.class, () -> service.reserve(1L, 2L, 1));
        assertThrows(ResourceNotFoundException.class, () -> service.listReservationsForJob(1L));
        setJobStatus(1L, JobStatus.SCHEDULED);
        assertEquals(25, part(2).available());
    }

    // ------------------------------------------------------------------ EC-8 (cancellation half)

    @Test
    void ec8_cancellingAJobDoesNotImplicitlyReleaseItsReservations() {
        ReservationView held = service.reserve(1L, 2L, 3);
        setJobStatus(1L, JobStatus.CANCELLED);

        List<ReservationView> list = service.listReservationsForJob(1L);
        assertEquals(1, list.size(), "listing still works for a cancelled job");
        assertEquals(ReservationStatus.ACTIVE, list.get(0).status(), "cancel must not release");
        assertEquals(22, part(2).available(), "cancel must not restore stock");
        assertThrows(ReservationConflictException.class, () -> service.reserve(1L, 2L, 1));
        assertEquals(22, part(2).available());

        assertEquals(ReservationStatus.RELEASED, service.release(held.id()).status(),
                "release is still allowed for a cancelled job's reservation");
        assertEquals(25, part(2).available());
        // EC-8 schedule-change half: no reschedule endpoint exists, so it is not testable (see test-plan.md).
    }
}
