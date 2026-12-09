import { Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable, forkJoin, of } from 'rxjs';
import { map, switchMap } from 'rxjs/operators';
import { environment } from '../../environments/environment';
import { Job } from '../models/job.model';
import { Part, Reservation, CreateReservationRequest } from '../models/part.model';
import { TechnicianService } from './technician.service';

@Injectable({ providedIn: 'root' })
export class PartsReservationService {

  private readonly baseUrl = environment.apiBaseUrl;

  constructor(private http: HttpClient, private technicianService: TechnicianService) {}

  getParts(): Observable<Part[]> {
    return this.http.get<Part[]>(`${this.baseUrl}/parts`);
  }

  /** All jobs across all technicians (Feature 1 endpoints), so a dispatcher can pick one by name. */
  getAllJobs(): Observable<Job[]> {
    return this.technicianService.getTechnicians().pipe(
      switchMap(technicians => technicians.length === 0
        ? of([] as Job[][])
        : forkJoin(technicians.map(t => this.technicianService.getJobsForTechnician(t.id)))),
      map(jobLists => jobLists.reduce((all, list) => all.concat(list), [] as Job[]))
    );
  }

  getReservationsForJob(jobId: number): Observable<Reservation[]> {
    return this.http.get<Reservation[]>(`${this.baseUrl}/jobs/${jobId}/reservations`);
  }

  reserve(jobId: number, request: CreateReservationRequest): Observable<Reservation> {
    return this.http.post<Reservation>(`${this.baseUrl}/jobs/${jobId}/reservations`, request);
  }

  release(reservationId: number): Observable<Reservation> {
    return this.http.post<Reservation>(`${this.baseUrl}/reservations/${reservationId}/release`, {});
  }
}
