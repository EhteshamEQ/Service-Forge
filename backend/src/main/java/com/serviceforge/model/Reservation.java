package com.serviceforge.model;

import java.time.LocalDateTime;

/**
 * A reservation of part stock for a job. Mutable only in {@code status}, and only while the
 * store's parts lock is held. Instances never leave the data/service layers; callers see
 * {@code ReservationView} snapshots.
 */
public class Reservation {

    private final Long id;
    private final Long jobId;
    private final Long partId;
    private final int quantity;
    private final LocalDateTime createdAt;
    private ReservationStatus status;

    public Reservation(Long id, Long jobId, Long partId, int quantity,
                       ReservationStatus status, LocalDateTime createdAt) {
        this.id = id;
        this.jobId = jobId;
        this.partId = partId;
        this.quantity = quantity;
        this.status = status;
        this.createdAt = createdAt;
    }

    public Long getId() {
        return id;
    }

    public Long getJobId() {
        return jobId;
    }

    public Long getPartId() {
        return partId;
    }

    public int getQuantity() {
        return quantity;
    }

    public LocalDateTime getCreatedAt() {
        return createdAt;
    }

    public ReservationStatus getStatus() {
        return status;
    }

    public void setStatus(ReservationStatus status) {
        this.status = status;
    }
}
