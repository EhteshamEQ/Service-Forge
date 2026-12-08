import { Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable, forkJoin, of } from 'rxjs';
import { map, switchMap } from 'rxjs/operators';
import { environment } from '../../environments/environment';
import { Technician } from '../models/technician.model';
import { Job } from '../models/job.model';
import { Part, Reservation, CreateReservationRequest } from '../models/part.model';

@Injectable({ providedIn: 'root' })
export class PartsReservationService {

  private readonly baseUrl = environment.apiBaseUrl;

  constructor(private http: HttpClient) {}

  getParts(): Observable<Part[]> {
    return this.http.get<Part[]>(`${this.baseUrl}/parts`);
  }

  /** All jobs across all technicians (Feature 1 endpoints), so a dispatcher can pick one by name. */
  getAllJobs(): Observable<Job[]> {
    return this.http.get<Technician[]>(`${this.baseUrl}/technicians`).pipe(
      switchMap(technicians => technicians.length === 0
        ? of([] as Job[][])
        : forkJoin(technicians.map(t =>
            this.http.get<Job[]>(`${this.baseUrl}/technicians/${t.id}/jobs`)))),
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
