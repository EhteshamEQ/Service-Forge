package com.serviceforge.dto;

/**
 * Shared wording and text handling for request validation, so a rule that is enforced in more than
 * one layer (and any caller text echoed back in an error body) is defined in exactly one place.
 */
public final class RequestText {

    /** Longest slice of caller-supplied text that may be echoed in an error message. */
    public static final int MAX_ECHO_LENGTH = 80;

    /** The quantity rule message, used by both the request DTO and the reservation service. */
    public static final String QUANTITY_AT_LEAST_ONE = "quantity must be a whole number of at least 1";

    private RequestText() {
    }

    /**
     * Returns caller text safe to echo: at most {@link #MAX_ECHO_LENGTH} characters, with "..."
     * appended when it was cut. Shorter text is returned unchanged.
     */
    public static String capForEcho(String text) {
        String value = String.valueOf(text);
        if (value.length() <= MAX_ECHO_LENGTH) {
            return value;
        }
        int end = MAX_ECHO_LENGTH;
        if (Character.isHighSurrogate(value.charAt(end - 1))) {
            end--; // never leave half of a surrogate pair at the cut
        }
        return value.substring(0, end) + "...";
    }
}
