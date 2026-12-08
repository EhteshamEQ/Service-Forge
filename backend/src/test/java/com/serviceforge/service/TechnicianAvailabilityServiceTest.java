package com.serviceforge.service;

import com.serviceforge.data.MockDataStore;
import com.serviceforge.dto.TechnicianAvailabilityView;
import com.serviceforge.model.Job;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

import java.time.LocalDateTime;
import java.util.List;
import java.util.Optional;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

class TechnicianAvailabilityServiceTest {

    private MockDataStore dataStore;
    private TechnicianAvailabilityService service;

    @BeforeEach
    void setUp() {
        dataStore = new MockDataStore();
        dataStore.seed();
        service = new TechnicianAvailabilityService(dataStore);
    }

    @Test
    void booksAJobForAnAvailableTechnician() {
        LocalDateTime start = secondSeededJobEnd().plusMinutes(TechnicianAvailabilityService.TRAVEL_BUFFER_MINUTES);
        LocalDateTime end = start.plusHours(1);

        Job job = service.bookJob(1L, "New Customer", start, end);

        assertEquals("New Customer", job.getCustomerName());
        assertEquals(1L, job.getTechnicianId());
        assertEquals(start, job.getStartTime());
        assertEquals(end, job.getEndTime());
        assertEquals(4L, job.getId());
        assertTrue(dataStore.getJobsForTechnician(1L).contains(job));
    }

    @Test
    void rejectsABookingContainedWithinAnExistingJob() {
        LocalDateTime start = firstSeededJobStart();
        LocalDateTime end = start.plusHours(1);
        // Technician 1 already has a seeded job starting at 09:00 (see MockDataStore.seed()).

        assertThrows(IllegalStateException.class, () -> service.bookJob(1L, "Conflicting Customer", start, end));
    }

    @Test
    void rejectsAnOverlappingBookingWithADifferentStartTime() {
        LocalDateTime start = firstSeededJobStart().plusHours(1);
        LocalDateTime end = start.plusHours(2);

        assertThrows(IllegalStateException.class, () -> service.bookJob(1L, "Conflicting Customer", start, end));
    }

    @Test
    void rejectsABookingWhoseTravelBufferOverlapsTheNextExistingJob() {
        LocalDateTime start = firstSeededJobStart().minusHours(1);
        LocalDateTime end = firstSeededJobStart().minusMinutes(30);

        assertThrows(IllegalStateException.class, () -> service.bookJob(1L, "Too Close Customer", start, end));
    }

    @Test
    void rejectsABookingThatFallsWithinTheTravelBuffer() {
        LocalDateTime start = firstSeededJobEnd().plusMinutes(30);
        LocalDateTime end = start.plusMinutes(30);

        assertThrows(IllegalStateException.class, () -> service.bookJob(1L, "Too Soon Customer", start, end));
    }

    @Test
    void acceptsABookingStartingWhenTheTravelBufferEnds() {
        LocalDateTime start = firstSeededJobEnd().plusMinutes(TechnicianAvailabilityService.TRAVEL_BUFFER_MINUTES);
        LocalDateTime end = start.plusMinutes(30);

        Job job = service.bookJob(1L, "On Time Customer", start, end);

        assertEquals("On Time Customer", job.getCustomerName());
    }

    @Test
    void allowsDifferentTechniciansToHaveJobsAtTheSameTime() {
        LocalDateTime start = firstSeededJobStart();
        LocalDateTime end = start.plusHours(1);

        Job job = service.bookJob(3L, "Another Technician's Customer", start, end);

        assertEquals(3L, job.getTechnicianId());
        assertEquals("Another Technician's Customer", job.getCustomerName());
    }

    @Test
    void doesNotPersistABookingThatConflicts() {
        int existingJobCount = dataStore.getJobsForTechnician(1L).size();
        LocalDateTime start = firstSeededJobStart().plusHours(1);

        assertThrows(IllegalStateException.class,
                () -> service.bookJob(1L, "Conflicting Customer", start, start.plusHours(1)));

        assertEquals(existingJobCount, dataStore.getJobsForTechnician(1L).size());
    }

    @Test
    void throwsForAnUnknownTechnician() {
        LocalDateTime start = LocalDateTime.now().plusDays(1);
        LocalDateTime end = start.plusHours(1);

        assertThrows(IllegalArgumentException.class, () -> service.bookJob(999L, "Nobody", start, end));
    }

    @Test
    void exposesSeededTechniciansAndFindsThemById() {
        assertEquals(3, service.getAllTechnicians().size());
        assertTrue(service.findTechnician(1L).isPresent());
        assertEquals("Jordan Reyes", service.findTechnician(1L).orElseThrow().getName());
        assertEquals(Optional.empty(), service.findTechnician(999L));
    }

    @Test
    void returnsJobsOnlyForTheRequestedTechnician() {
        List<Job> technicianOneJobs = service.getJobsForTechnician(1L);
        List<Job> technicianTwoJobs = service.getJobsForTechnician(2L);

        assertEquals(2, technicianOneJobs.size());
        assertEquals(1, technicianTwoJobs.size());
        assertTrue(technicianOneJobs.stream().allMatch(job -> job.getTechnicianId().equals(1L)));
        assertTrue(technicianTwoJobs.stream().allMatch(job -> job.getTechnicianId().equals(2L)));
    }

    @Test
    void checkAvailabilityReportsFreeWindowExactlyAtTheTravelBufferBoundary() {
        LocalDateTime start = secondSeededJobEnd().plusMinutes(TechnicianAvailabilityService.TRAVEL_BUFFER_MINUTES);

        TechnicianAvailabilityView view = service.checkAvailability(1L, start, start.plusHours(1), null);

        assertTrue(view.available());
        assertEquals(TechnicianAvailabilityService.TRAVEL_BUFFER_MINUTES, view.bufferMinutes());
        assertNull(view.conflictingJobId());
    }

    @Test
    void checkAvailabilityReportsConflictOneMinuteInsideTheTravelBuffer() {
        LocalDateTime start = secondSeededJobEnd()
                .plusMinutes(TechnicianAvailabilityService.TRAVEL_BUFFER_MINUTES - 1);

        TechnicianAvailabilityView view = service.checkAvailability(1L, start, start.plusHours(1), null);

        assertFalse(view.available());
        assertEquals(2L, view.conflictingJobId());
    }

    @Test
    void checkAvailabilityReportsTheEarliestConflictWhenSeveralJobsOverlap() {
        LocalDateTime start = firstSeededJobStart().plusHours(1);
        LocalDateTime end = secondSeededJobEnd();

        TechnicianAvailabilityView view = service.checkAvailability(1L, start, end, null);

        assertFalse(view.available());
        assertEquals(1L, view.conflictingJobId());
    }

    @Test
    void checkAvailabilityIgnoresTheExcludedJobOnly() {
        LocalDateTime start = firstSeededJobStart();
        LocalDateTime end = firstSeededJobEnd();

        assertTrue(service.checkAvailability(1L, start, end, 1L).available());
        assertFalse(service.checkAvailability(1L, start, end, 2L).available());
    }

    @Test
    void checkAvailabilityIgnoresAnExcludedJobIdThatDoesNotExist() {
        LocalDateTime start = firstSeededJobStart();

        TechnicianAvailabilityView view = service.checkAvailability(1L, start, start.plusHours(1), 999L);

        assertFalse(view.available());
        assertEquals(1L, view.conflictingJobId());
    }

    @Test
    void checkAvailabilityDoesNotChangeBookings() {
        LocalDateTime start = firstSeededJobStart();

        service.checkAvailability(1L, start, start.plusHours(1), null);

        assertEquals(2, dataStore.getJobsForTechnician(1L).size());
    }

    @Test
    void checkAvailabilityRejectsAnUnknownTechnician() {
        LocalDateTime start = firstSeededJobStart();

        assertThrows(IllegalArgumentException.class,
                () -> service.checkAvailability(99L, start, start.plusHours(1), null));
    }

    private LocalDateTime firstSeededJobStart() {
        return dataStore.getJobsForTechnician(1L).get(0).getStartTime();
    }

    private LocalDateTime firstSeededJobEnd() {
        return dataStore.getJobsForTechnician(1L).get(0).getEndTime();
    }

    private LocalDateTime secondSeededJobEnd() {
        return dataStore.getJobsForTechnician(1L).get(1).getEndTime();
    }
}
