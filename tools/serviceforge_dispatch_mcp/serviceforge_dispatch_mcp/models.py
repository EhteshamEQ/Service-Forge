"""Typed tool outputs. Backend `id` fields are renamed to partId / reservationId."""

from __future__ import annotations

from pydantic import BaseModel


class PartStock(BaseModel):
    partId: int
    name: str
    onHand: int
    available: int


class ReservationResult(BaseModel):
    reservationId: int
    jobId: int
    partId: int
    partName: str
    quantity: int
    status: str
    createdAt: str
    notesScreened: bool = False


class AvailabilityResult(BaseModel):
    technicianId: int
    available: bool
    bufferMinutes: int
    conflictingJobId: int | None
    windowStart: str
    windowEnd: str
