package com.serviceforge.service;

/** An identifier (part, job or reservation) does not identify anything. Mapped to 404. */
public class ResourceNotFoundException extends RuntimeException {

    public ResourceNotFoundException(String message) {
        super(message);
    }
}
