export type ReservationStatus = 'ACTIVE' | 'RELEASED';

export interface Part {
  id: number;
  name: string;
  onHand: number;
  available: number;
}

export interface Reservation {
  id: number;
  jobId: number;
  partId: number;
  partName: string;
  quantity: number;
  status: ReservationStatus;
  createdAt: string;  // ISO local date-time string
}

export interface CreateReservationRequest {
  partId: number | null;
  quantity: number | null;
}
