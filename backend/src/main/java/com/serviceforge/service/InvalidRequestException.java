package com.serviceforge.service;

/** The request is malformed or carries an invalid quantity. Mapped to 400. */
public class InvalidRequestException extends RuntimeException {

    public InvalidRequestException(String message) {
        super(message);
    }
}
