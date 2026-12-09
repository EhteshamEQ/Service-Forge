package com.serviceforge.controller;

import com.serviceforge.dto.ApiError;
import com.serviceforge.dto.CreateReservationRequest;
import com.serviceforge.dto.PartView;
import com.serviceforge.dto.RequestText;
import com.serviceforge.dto.ReservationView;
import com.serviceforge.service.InvalidRequestException;
import com.serviceforge.service.PartsReservationService;
import com.serviceforge.service.ReservationConflictException;
import com.serviceforge.service.ResourceNotFoundException;
import org.springframework.http.ResponseEntity;
import org.springframework.http.converter.HttpMessageNotReadableException;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.method.annotation.MethodArgumentTypeMismatchException;

import java.util.List;

/**
 * Feature 2 REST API. Error handling is deliberately controller-local (no global
 * {@code @ControllerAdvice}) so Feature 1 controllers keep their existing error bodies.
 */
@RestController
public class PartsReservationController {

    private final PartsReservationService reservationService;

    public PartsReservationController(PartsReservationService reservationService) {
        this.reservationService = reservationService;
    }

    @GetMapping("/api/parts")
    public ResponseEntity<List<PartView>> listParts() {
        return ResponseEntity.ok(reservationService.listParts());
    }

    @GetMapping("/api/parts/{partId}")
    public ResponseEntity<PartView> getPart(@PathVariable Long partId) {
        return ResponseEntity.ok(reservationService.getPart(partId));
    }

    @PostMapping("/api/jobs/{jobId}/reservations")
    public ResponseEntity<ReservationView> reserve(@PathVariable Long jobId,
                                                   @RequestBody CreateReservationRequest request) {
        // Body shape first (400), then identifiers (404), then state conflicts (409).
        int quantity = request.validatedQuantity();
        Long partId = request.validatedPartId();
        return ResponseEntity.status(201).body(reservationService.reserve(jobId, partId, quantity));
    }

    @GetMapping("/api/jobs/{jobId}/reservations")
    public ResponseEntity<List<ReservationView>> listReservations(@PathVariable Long jobId) {
        return ResponseEntity.ok(reservationService.listReservationsForJob(jobId));
    }

    @PostMapping("/api/reservations/{reservationId}/release")
    public ResponseEntity<ReservationView> release(@PathVariable Long reservationId) {
        return ResponseEntity.ok(reservationService.release(reservationId));
    }

    @ExceptionHandler(ResourceNotFoundException.class)
    public ResponseEntity<ApiError> handleNotFound(ResourceNotFoundException e) {
        return ResponseEntity.status(404).body(new ApiError(e.getMessage()));
    }

    @ExceptionHandler(MethodArgumentTypeMismatchException.class)
    public ResponseEntity<ApiError> handleBadPathId(MethodArgumentTypeMismatchException e) {
        return ResponseEntity.status(404).body(new ApiError("No such identifier: " + RequestText.capForEcho(String.valueOf(e.getValue()))));
    }

    @ExceptionHandler(InvalidRequestException.class)
    public ResponseEntity<ApiError> handleInvalid(InvalidRequestException e) {
        return ResponseEntity.status(400).body(new ApiError(e.getMessage()));
    }

    @ExceptionHandler(HttpMessageNotReadableException.class)
    public ResponseEntity<ApiError> handleUnreadable(HttpMessageNotReadableException e) {
        return ResponseEntity.status(400).body(new ApiError("Request body is missing or not valid JSON"));
    }

    @ExceptionHandler(ReservationConflictException.class)
    public ResponseEntity<ApiError> handleConflict(ReservationConflictException e) {
        return ResponseEntity.status(409).body(new ApiError(e.getMessage()));
    }
}
