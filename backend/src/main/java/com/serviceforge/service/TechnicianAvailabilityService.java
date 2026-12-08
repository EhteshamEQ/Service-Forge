package com.serviceforge.service;

import com.serviceforge.data.MockDataStore;
import com.serviceforge.dto.TechnicianAvailabilityView;
import com.serviceforge.model.Job;
import com.serviceforge.model.JobStatus;
import com.serviceforge.model.Technician;
import org.springframework.stereotype.Service;

import java.time.LocalDateTime;
import java.util.Comparator;
import java.util.List;
import java.util.Optional;

/**
 * Feature 1 — Technician Availability Calendar.
 *
 * See pipeline/features/feature-1-technician-availability.md for the spec this was built against,
 * and pipeline/decisions/feature-1-decisions.md for the decisions referenced below.
 */
@Service
public class TechnicianAvailabilityService {

    /**
     * Decision (see pipeline/decisions/feature-1-decisions.md): every booked job reserves an
     * additional 45-minute travel buffer on top of its own start/end time, to account for the
     * technician getting to the next job. This is what actually limits how many jobs can be
     * scheduled for one technician in a day — anything reasoning about daily capacity needs
     * this number, not a guess.
     */
    public static final int TRAVEL_BUFFER_MINUTES = 45;

    private final MockDataStore dataStore;

    public TechnicianAvailabilityService(MockDataStore dataStore) {
        this.dataStore = dataStore;
    }

    public List<Technician> getAllTechnicians() {
        return dataStore.getAllTechnicians();
    }

    public Optional<Technician> findTechnician(Long technicianId) {
        return dataStore.findTechnician(technicianId);
    }

    public List<Job> getJobsForTechnician(Long technicianId) {
        return dataStore.getJobsForTechnician(technicianId);
    }

    /** Books a new job, rejecting overlapping reservations for the same technician. */
    public Job bookJob(Long technicianId, String customerName, LocalDateTime startTime, LocalDateTime endTime) {
        Technician technician = dataStore.findTechnician(technicianId)
                .orElseThrow(() -> new IllegalArgumentException("No technician with id " + technicianId));

        List<Job> existingJobs = dataStore.getJobsForTechnician(technicianId);

        boolean hasConflict = existingJobs.stream()
                .anyMatch(existing -> hasReservationOverlap(existing, startTime, endTime));

        if (hasConflict) {
            throw new IllegalStateException(
                    "Technician " + technician.getName() + " has a conflicting job during that time window");
        }

        Job job = new Job(dataStore.nextJobId(), technicianId, customerName, startTime, endTime, JobStatus.SCHEDULED);
        return dataStore.save(job);
    }

    /**
     * Read-only availability check using the same overlap rule as {@link #bookJob}. Every job of the
     * technician counts regardless of status; {@code excludeJobId} (may be null or unknown) is ignored
     * when matching. With several conflicts, the job with the earliest start (lowest id on a tie) is reported.
     */
    public TechnicianAvailabilityView checkAvailability(Long technicianId, LocalDateTime start,
                                                        LocalDateTime end, Long excludeJobId) {
        dataStore.findTechnician(technicianId)
                .orElseThrow(() -> new IllegalArgumentException("No technician with id " + technicianId));

        Optional<Job> conflict = dataStore.getJobsForTechnician(technicianId).stream()
                .filter(existing -> excludeJobId == null || !excludeJobId.equals(existing.getId()))
                .filter(existing -> hasReservationOverlap(existing, start, end))
                .min(Comparator.comparing(Job::getStartTime).thenComparing(Job::getId));

        return new TechnicianAvailabilityView(technicianId, conflict.isEmpty(), TRAVEL_BUFFER_MINUTES,
                conflict.map(Job::getId).orElse(null));
    }

    private boolean hasReservationOverlap(Job existing, LocalDateTime candidateStart, LocalDateTime candidateEnd) {
        return overlapsWithBuffer(existing.getStartTime(), existing.getEndTime(), candidateStart, candidateEnd);
    }

    static boolean overlapsWithBuffer(LocalDateTime existingStart, LocalDateTime existingEnd,
                                      LocalDateTime candidateStart, LocalDateTime candidateEnd) {
        LocalDateTime existingReservedEnd = existingEnd.plusMinutes(TRAVEL_BUFFER_MINUTES);
        LocalDateTime candidateReservedEnd = candidateEnd.plusMinutes(TRAVEL_BUFFER_MINUTES);

        return candidateStart.isBefore(existingReservedEnd)
                && existingStart.isBefore(candidateReservedEnd);
    }
}
