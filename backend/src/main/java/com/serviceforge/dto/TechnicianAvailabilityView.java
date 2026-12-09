package com.serviceforge.dto;

/** Result of an availability check for one technician and one time window. */
public record TechnicianAvailabilityView(Long technicianId, boolean available, int bufferMinutes,
                                         Long conflictingJobId) {
}
