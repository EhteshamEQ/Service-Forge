package com.serviceforge.dto;

import com.fasterxml.jackson.databind.JsonNode;
import com.serviceforge.service.InvalidRequestException;
import com.serviceforge.service.ResourceNotFoundException;

/**
 * Body of {@code POST /api/jobs/{jobId}/reservations}. Fields are bound as raw JSON nodes so the
 * integer-token rule is enforced here without reconfiguring the application-wide ObjectMapper
 * (Jackson's default coercion would otherwise accept {@code 1.0} or {@code "2"} as an int).
 */
public class CreateReservationRequest {

    private JsonNode partId;
    private JsonNode quantity;

    public JsonNode getPartId() {
        return partId;
    }

    public void setPartId(JsonNode partId) {
        this.partId = partId;
    }

    public JsonNode getQuantity() {
        return quantity;
    }

    public void setQuantity(JsonNode quantity) {
        this.quantity = quantity;
    }

    /**
     * Quantity is accepted only as an integer JSON token that fits in an int and is at least 1.
     *
     * @throws InvalidRequestException (400) for anything else
     */
    public int validatedQuantity() {
        if (quantity == null || quantity.isNull()) {
            throw new InvalidRequestException("quantity is required and must be a whole number of at least 1");
        }
        if (!quantity.isIntegralNumber() || !quantity.canConvertToInt() || quantity.intValue() < 1) {
            throw new InvalidRequestException(RequestText.QUANTITY_AT_LEAST_ONE);
        }
        return quantity.intValue();
    }

    /**
     * A missing or null partId is a 400 (incomplete body). A present partId that is not an integer
     * token within long range cannot identify a part, so it is a 404 like any other unmatched id.
     */
    public Long validatedPartId() {
        if (partId == null || partId.isNull()) {
            throw new InvalidRequestException("partId is required");
        }
        if (!partId.isIntegralNumber() || !partId.canConvertToLong()) {
            throw new ResourceNotFoundException("No part with id " + RequestText.capForEcho(partId.asText()));
        }
        return partId.longValue();
    }
}
