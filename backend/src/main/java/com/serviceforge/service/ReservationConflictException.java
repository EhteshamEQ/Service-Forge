package com.serviceforge.service;

/** The request conflicts with current state (insufficient stock, or job not booked). Mapped to 409. */
public class ReservationConflictException extends RuntimeException {

    public ReservationConflictException(String message) {
        super(message);
    }
}
