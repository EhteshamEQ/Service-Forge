package com.serviceforge.model;

/**
 * A stocked part. On-hand quantity is fixed for the life of the process: reserving or releasing
 * never changes it (available quantity is derived from active reservations).
 */
public class Part {

    private final Long id;
    private final String name;
    private final int onHandQuantity;

    public Part(Long id, String name, int onHandQuantity) {
        this.id = id;
        this.name = name;
        this.onHandQuantity = onHandQuantity;
    }

    public Long getId() {
        return id;
    }

    public String getName() {
        return name;
    }

    public int getOnHandQuantity() {
        return onHandQuantity;
    }
}
