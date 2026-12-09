package com.serviceforge.service;

import com.serviceforge.data.MockDataStore;
import com.serviceforge.dto.PartView;
import com.serviceforge.dto.RequestText;
import com.serviceforge.dto.ReservationView;
import com.serviceforge.model.JobStatus;
import com.serviceforge.model.Part;
import com.serviceforge.model.Reservation;
import com.serviceforge.model.ReservationStatus;
import org.springframework.stereotype.Service;

import java.util.Collections;
import java.util.List;

/**
 * Parts reservation logic. Every read and write of parts/reservations runs inside the store's
 * single parts lock, and every return value is an immutable view built inside that lock.
 * Available quantity is derived on every read: on-hand minus ACTIVE reservation quantities.
 */
@Service
public class PartsReservationService {

    private final MockDataStore store;

    public PartsReservationService(MockDataStore store) {
        this.store = store;
    }

    public List<PartView> listParts() {
        return store.withPartsLock(() -> {
            List<PartView> views = store.allParts().stream().map(this::toView).toList();
            return Collections.unmodifiableList(views);
        });
    }

    public PartView getPart(Long partId) {
        return store.withPartsLock(() -> toView(requirePart(partId)));
    }

    /**
     * Reserves {@code quantity} of a part for a SCHEDULED job. Check and write happen in one critical
     * section; every failure throws before any write.
     */
    public ReservationView reserve(Long jobId, Long partId, int quantity) {
        return store.withPartsLock(() -> {
            if (quantity < 1) {
                throw new InvalidRequestException(RequestText.QUANTITY_AT_LEAST_ONE);
            }
            JobStatus jobStatus = store.findJobStatus(jobId)
                    .orElseThrow(() -> new ResourceNotFoundException("No job with id " + jobId));
            Part part = requirePart(partId);
            if (jobStatus != JobStatus.SCHEDULED) {
                throw new ReservationConflictException(
                        "Job " + jobId + " is not booked (status " + jobStatus + "); parts can only be reserved for booked jobs");
            }
            int available = availableOf(part);
            if (quantity > available) {
                throw new ReservationConflictException("Only " + available + " of '" + part.getName()
                        + "' available; requested " + quantity);
            }
            Reservation reservation = store.addReservation(jobId, partId, quantity);
            return toView(reservation, part);
        });
    }

    /** Lists a job's reservations. Allowed for any existing job, whatever its status. */
    public List<ReservationView> listReservationsForJob(Long jobId) {
        return store.withPartsLock(() -> {
            store.findJobStatus(jobId)
                    .orElseThrow(() -> new ResourceNotFoundException("No job with id " + jobId));
            List<ReservationView> views = store.findReservationsForJob(jobId).stream()
                    .map(r -> toView(r, requirePart(r.getPartId())))
                    .toList();
            return Collections.unmodifiableList(views);
        });
    }

    /**
     * Releases a reservation. ACTIVE becomes RELEASED; an already RELEASED reservation is left
     * unchanged. Nothing is stored that could be restored twice, since availability is derived.
     */
    public ReservationView release(Long reservationId) {
        return store.withPartsLock(() -> {
            Reservation reservation = store.findReservation(reservationId)
                    .orElseThrow(() -> new ResourceNotFoundException("No reservation with id " + reservationId));
            if (reservation.getStatus() == ReservationStatus.ACTIVE) {
                reservation.setStatus(ReservationStatus.RELEASED);
            }
            return toView(reservation, requirePart(reservation.getPartId()));
        });
    }

    // --- helpers: callers must already hold the parts lock ---

    private Part requirePart(Long partId) {
        return store.findPart(partId)
                .orElseThrow(() -> new ResourceNotFoundException("No part with id " + partId));
    }

    private int availableOf(Part part) {
        return part.getOnHandQuantity() - store.activeQuantityFor(part.getId());
    }

    private PartView toView(Part part) {
        return new PartView(part.getId(), part.getName(), part.getOnHandQuantity(), availableOf(part));
    }

    private ReservationView toView(Reservation r, Part part) {
        return new ReservationView(r.getId(), r.getJobId(), r.getPartId(), part.getName(),
                r.getQuantity(), r.getStatus(), r.getCreatedAt());
    }
}
