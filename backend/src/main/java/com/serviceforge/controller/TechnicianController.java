package com.serviceforge.controller;

import com.serviceforge.dto.ApiError;
import com.serviceforge.model.Job;
import com.serviceforge.model.Technician;
import com.serviceforge.service.TechnicianAvailabilityService;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import java.time.LocalDateTime;
import java.time.format.DateTimeParseException;
import java.util.List;

@RestController
@RequestMapping("/api/technicians")
public class TechnicianController {

    private final TechnicianAvailabilityService availabilityService;

    public TechnicianController(TechnicianAvailabilityService availabilityService) {
        this.availabilityService = availabilityService;
    }

    @GetMapping
    public ResponseEntity<List<Technician>> getAllTechnicians() {
        return ResponseEntity.ok(availabilityService.getAllTechnicians());
    }

    @GetMapping("/{id}")
    public ResponseEntity<?> getTechnician(@PathVariable Long id) {
        return availabilityService.findTechnician(id)
                .<ResponseEntity<?>>map(ResponseEntity::ok)
                .orElseGet(() -> ResponseEntity.status(404).body(new ApiError("No technician with id " + id)));
    }

    @GetMapping("/{id}/jobs")
    public ResponseEntity<?> getJobsForTechnician(@PathVariable Long id) {
        if (availabilityService.findTechnician(id).isEmpty()) {
            return ResponseEntity.status(404).body(new ApiError("No technician with id " + id));
        }
        List<Job> jobs = availabilityService.getJobsForTechnician(id);
        return ResponseEntity.ok(jobs);
    }

    /**
     * Read-only availability check. Params are declared as optional Strings and validated here so every
     * failure is an ApiError 400 (a missing required param would otherwise get Spring's default body),
     * and an unknown technician is reported (404) before any parameter problem.
     */
    @GetMapping("/{id}/availability")
    public ResponseEntity<?> checkAvailability(@PathVariable Long id,
                                               @RequestParam(required = false) String start,
                                               @RequestParam(required = false) String end,
                                               @RequestParam(required = false) String excludeJobId) {
        if (availabilityService.findTechnician(id).isEmpty()) {
            return ResponseEntity.status(404).body(new ApiError("No technician with id " + id));
        }
        LocalDateTime startTime;
        LocalDateTime endTime;
        Long excludeId = null;
        try {
            startTime = parseDateTime(start, "start");
            endTime = parseDateTime(end, "end");
            if (!startTime.isBefore(endTime)) {
                return ResponseEntity.status(400).body(new ApiError("end must be after start"));
            }
            if (excludeJobId != null) {
                excludeId = parsePositiveId(excludeJobId, "excludeJobId");
            }
        } catch (IllegalArgumentException e) {
            return ResponseEntity.status(400).body(new ApiError(e.getMessage()));
        }
        return ResponseEntity.ok(availabilityService.checkAvailability(id, startTime, endTime, excludeId));
    }

    private static LocalDateTime parseDateTime(String value, String name) {
        if (value == null || value.isBlank()) {
            throw new IllegalArgumentException(name + " is required (ISO-8601 local date-time, e.g. 2026-12-09T14:00)");
        }
        try {
            return LocalDateTime.parse(value.trim());
        } catch (DateTimeParseException e) {
            throw new IllegalArgumentException(
                    name + " must be an ISO-8601 local date-time, e.g. 2026-12-09T14:00");
        }
    }

    private static Long parsePositiveId(String value, String name) {
        try {
            long parsed = Long.parseLong(value.trim());
            if (parsed >= 1) {
                return parsed;
            }
        } catch (NumberFormatException ignored) {
            // fall through to the shared message
        }
        throw new IllegalArgumentException(name + " must be a whole number of at least 1");
    }
}
