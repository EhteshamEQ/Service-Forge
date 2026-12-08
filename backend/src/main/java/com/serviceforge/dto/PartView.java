package com.serviceforge.dto;

/** Immutable snapshot of a part, built while the parts lock is held. */
public record PartView(Long id, String name, int onHand, int available) {
}
