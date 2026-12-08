package com.serviceforge.data;

import com.serviceforge.model.Job;
import com.serviceforge.model.JobStatus;
import org.junit.jupiter.api.Test;
import org.springframework.test.util.ReflectionTestUtils;

import java.time.LocalDateTime;
import java.util.List;
import java.util.Optional;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

/**
 * ADR required test: findJobStatus null-safety. A null job slot or a null status yields "not found"
 * (empty Optional, which the service maps to 404), never an NPE/500.
 */
class MockDataStoreFindJobStatusTest {

    private static Job job(Long id, JobStatus status) {
        LocalDateTime t = LocalDateTime.of(2030, 1, 1, 9, 0);
        return new Job(id, 1L, "c", t, t.plusHours(1), status);
    }

    @Test
    void nullSlotInSnapshotIsSkippedAndDoesNotThrow() {
        Object[] snapshot = {null, job(1L, JobStatus.SCHEDULED), null};
        assertEquals(Optional.of(JobStatus.SCHEDULED), MockDataStore.findStatusIn(snapshot, 1L));
        assertTrue(MockDataStore.findStatusIn(snapshot, 2L).isEmpty(), "unknown id with null slots present -> empty");
        assertTrue(MockDataStore.findStatusIn(new Object[]{null}, 1L).isEmpty());
        assertTrue(MockDataStore.findStatusIn(new Object[0], 1L).isEmpty());
    }

    @Test
    void nullStatusIsTreatedAsNotFound() {
        Object[] snapshot = {job(1L, null)};
        assertTrue(MockDataStore.findStatusIn(snapshot, 1L).isEmpty());
    }

    @Test
    void nullIdToLookUpIsNotFoundNotNpe() {
        assertTrue(MockDataStore.findStatusIn(new Object[]{job(1L, JobStatus.SCHEDULED)}, null).isEmpty());
    }

    @Test
    @SuppressWarnings("unchecked")
    void findJobStatusOnLiveStoreWithNullSlotAndNullStatus() {
        MockDataStore store = new MockDataStore();
        store.seed();
        ((List<Object>) ReflectionTestUtils.getField(store, "jobs")).add(null); // test-only: simulate a racy null slot
        store.getAllJobs().stream().filter(j -> j != null && j.getId() == 2L).findFirst().orElseThrow().setStatus(null);

        assertEquals(Optional.of(JobStatus.SCHEDULED), store.findJobStatus(1L));
        assertTrue(store.findJobStatus(2L).isEmpty(), "null status -> not found");
        assertTrue(store.findJobStatus(999L).isEmpty(), "unknown id with a null slot present -> not found");
    }
}
