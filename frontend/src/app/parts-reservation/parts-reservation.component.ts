import { Component, OnInit } from '@angular/core';
import { Job } from '../models/job.model';
import { Part, Reservation } from '../models/part.model';
import { PartsReservationService } from '../services/parts-reservation.service';

@Component({
  selector: 'app-parts-reservation',
  templateUrl: './parts-reservation.component.html',
  styleUrls: ['./parts-reservation.component.css']
})
export class PartsReservationComponent implements OnInit {

  parts: Part[] = [];
  jobs: Job[] = [];
  reservations: Reservation[] = [];

  selectedJobId: number | null = null;
  selectedPartId: number | null = null;
  quantity: number | null = null;

  errorMessage = '';

  constructor(private partsService: PartsReservationService) {}

  ngOnInit(): void {
    this.loadParts();
    this.partsService.getAllJobs().subscribe({
      next: jobs => this.jobs = jobs,
      error: err => this.showError(err, 'Could not load jobs.')
    });
  }

  loadParts(): void {
    this.partsService.getParts().subscribe({
      next: parts => this.parts = parts,
      error: err => this.showError(err, 'Could not load parts.')
    });
  }

  selectJob(jobId: number | null): void {
    this.selectedJobId = jobId;
    this.errorMessage = '';
    this.loadReservations();
  }

  loadReservations(): void {
    if (this.selectedJobId === null) {
      this.reservations = [];
      return;
    }
    this.partsService.getReservationsForJob(this.selectedJobId).subscribe({
      next: reservations => this.reservations = reservations,
      error: err => this.showError(err, 'Could not load reservations.')
    });
  }

  reserve(): void {
    if (this.selectedJobId === null) {
      this.errorMessage = 'Select a job first.';
      return;
    }
    this.errorMessage = '';
    // The backend owns validation (quantity rules, unknown ids, stock); just send what was entered.
    this.partsService.reserve(this.selectedJobId, {
      partId: this.selectedPartId,
      quantity: this.quantity
    }).subscribe({
      next: () => {
        this.quantity = null;
        this.refresh();
      },
      error: err => this.showError(err, 'Could not reserve this part.')
    });
  }

  release(reservation: Reservation): void {
    this.errorMessage = '';
    this.partsService.release(reservation.id).subscribe({
      next: () => this.refresh(),
      error: err => this.showError(err, 'Could not release this reservation.')
    });
  }

  private refresh(): void {
    this.loadParts();
    this.loadReservations();
  }

  private showError(err: any, fallback: string): void {
    this.errorMessage = err?.error?.message || fallback;
  }
}
