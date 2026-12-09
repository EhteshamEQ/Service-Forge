package com.serviceforge.dto;

import com.serviceforge.model.ReservationStatus;

import java.time.LocalDateTime;

/** Immutable snapshot of a reservation, built while the parts lock is held. */
public record ReservationView(Long id, Long jobId, Long partId, String partName,
                              int quantity, ReservationStatus status, LocalDateTime createdAt) {
}
