package com.serviceforge.data;

import com.serviceforge.model.Job;
import com.serviceforge.model.JobStatus;
import com.serviceforge.model.Part;
import com.serviceforge.model.Reservation;
import com.serviceforge.model.ReservationStatus;
import com.serviceforge.model.Technician;
import jakarta.annotation.PostConstruct;
import org.springframework.stereotype.Component;

import java.time.LocalDateTime;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Objects;
import java.util.Optional;
import java.util.concurrent.atomic.AtomicLong;
import java.util.concurrent.locks.ReentrantLock;
import java.util.function.Supplier;
import java.util.stream.Collectors;

/**
 * In-memory mock data store. There is no real database in this repo (see AGENTS.md) —
 * everything here resets on restart, which is expected for a training boilerplate.
 */
@Component
public class MockDataStore {

    private final List<Technician> technicians = new ArrayList<>();
    private final List<Job> jobs = new ArrayList<>();
    private final AtomicLong jobIdSequence = new AtomicLong(1);

    // Feature 2 state: only touched while holding partsLock.
    private final List<Part> parts = new ArrayList<>();
    private final List<Reservation> reservations = new ArrayList<>();
    private final AtomicLong reservationIdSequence = new AtomicLong(1);
    private final ReentrantLock partsLock = new ReentrantLock();

    @PostConstruct
    public void seed() {
        // Seeded parts (illustrative). Part 4 has a single unit so the last-unit race is easy to exercise.
        parts.add(new Part(1L, "Compressor capacitor", 10));
        parts.add(new Part(2L, "Air filter 20x25", 25));
        parts.add(new Part(3L, "Digital thermostat", 5));
        parts.add(new Part(4L, "Refrigerant R-410A canister", 1));

        technicians.add(new Technician(1L, "Jordan Reyes", "North"));
        technicians.add(new Technician(2L, "Priya Nair", "South"));
        technicians.add(new Technician(3L, "Sam Okafor", "East"));

        // Seed a couple of non-overlapping jobs so the calendar isn't empty on first run.
        jobs.add(new Job(nextJobId(), 1L, "Acme Corp",
                LocalDateTime.now().withHour(9).withMinute(0).withSecond(0).withNano(0),
                LocalDateTime.now().withHour(11).withMinute(0).withSecond(0).withNano(0),
                JobStatus.SCHEDULED));
        jobs.add(new Job(nextJobId(), 1L, "Northwind Traders",
                LocalDateTime.now().withHour(14).withMinute(0).withSecond(0).withNano(0),
                LocalDateTime.now().withHour(15).withMinute(30).withSecond(0).withNano(0),
                JobStatus.SCHEDULED));
        jobs.add(new Job(nextJobId(), 2L, "Globex", LocalDateTime.now().withHour(10).withMinute(0).withSecond(0).withNano(0),
                LocalDateTime.now().withHour(12).withMinute(0).withSecond(0).withNano(0),
                JobStatus.SCHEDULED));
    }

    public List<Technician> getAllTechnicians() {
        return Collections.unmodifiableList(technicians);
    }

    public Optional<Technician> findTechnician(Long id) {
        return technicians.stream().filter(t -> t.getId().equals(id)).findFirst();
    }

    public List<Job> getJobsForTechnician(Long technicianId) {
        return jobs.stream()
                .filter(j -> j.getTechnicianId().equals(technicianId))
                .collect(Collectors.toList());
    }

    public List<Job> getAllJobs() {
        return Collections.unmodifiableList(jobs);
    }

    public Job save(Job job) {
        jobs.add(job);
        return job;
    }

    public Long nextJobId() {
        return jobIdSequence.getAndIncrement();
    }

    // ---------------------------------------------------------------------------------------
    // Feature 2 - parts and reservations.
    //
    // All part/reservation state is guarded by ONE lock. Callers run their whole check-and-write
    // inside withPartsLock(...); the raw accessors below refuse to run unless that lock is held.
    // Entities (Part, Reservation) must not escape the lock: callers build immutable views inside it.
    // ---------------------------------------------------------------------------------------

    /**
     * Read-only job lookup for Feature 2. Reads a copy of the job list (ArrayList#toArray does not
     * check modCount, so a concurrent bookJob cannot cause a ConcurrentModificationException here),
     * skips null slots, reads the status once, and returns empty for a missing job or a null status.
     */
    public Optional<JobStatus> findJobStatus(Long id) {
        return findStatusIn(jobs.toArray(), id);
    }

    static Optional<JobStatus> findStatusIn(Object[] snapshot, Long id) {
        for (Object slot : snapshot) {
            if (slot == null) {
                continue;
            }
            Job job = (Job) slot;
            if (Objects.equals(job.getId(), id)) {
                JobStatus status = job.getStatus();
                return Optional.ofNullable(status);
            }
        }
        return Optional.empty();
    }

    /** Runs {@code action} while holding the single parts/reservations lock. */
    public <T> T withPartsLock(Supplier<T> action) {
        partsLock.lock();
        try {
            return action.get();
        } finally {
            partsLock.unlock();
        }
    }

    /** Caller must hold the parts lock. */
    public List<Part> allParts() {
        requirePartsLock();
        return new ArrayList<>(parts);
    }

    /** Caller must hold the parts lock. */
    public Optional<Part> findPart(Long id) {
        requirePartsLock();
        return parts.stream().filter(p -> p.getId().equals(id)).findFirst();
    }

    /** Caller must hold the parts lock. */
    public List<Reservation> findReservationsForJob(Long jobId) {
        requirePartsLock();
        return reservations.stream()
                .filter(r -> r.getJobId().equals(jobId))
                .collect(Collectors.toList());
    }

    /** Caller must hold the parts lock. */
    public Optional<Reservation> findReservation(Long id) {
        requirePartsLock();
        return reservations.stream().filter(r -> r.getId().equals(id)).findFirst();
    }

    /** Sum of ACTIVE reservation quantities for a part. Caller must hold the parts lock. */
    public int activeQuantityFor(Long partId) {
        requirePartsLock();
        return reservations.stream()
                .filter(r -> r.getStatus() == ReservationStatus.ACTIVE && r.getPartId().equals(partId))
                .mapToInt(Reservation::getQuantity)
                .sum();
    }

    /** Appends a new ACTIVE reservation. Caller must hold the parts lock. */
    public Reservation addReservation(Long jobId, Long partId, int quantity) {
        requirePartsLock();
        Reservation reservation = new Reservation(reservationIdSequence.getAndIncrement(),
                jobId, partId, quantity, ReservationStatus.ACTIVE, LocalDateTime.now());
        reservations.add(reservation);
        return reservation;
    }

    private void requirePartsLock() {
        if (!partsLock.isHeldByCurrentThread()) {
            throw new IllegalStateException("Parts lock must be held to access parts/reservations");
        }
    }
}
