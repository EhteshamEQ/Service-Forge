import { NgModule } from '@angular/core';
import { BrowserModule } from '@angular/platform-browser';
import { HttpClientModule } from '@angular/common/http';
import { FormsModule } from '@angular/forms';

import { AppComponent } from './app.component';
import { TechnicianCalendarComponent } from './technician-calendar/technician-calendar.component';
import { PartsReservationComponent } from './parts-reservation/parts-reservation.component';

@NgModule({
  declarations: [
    AppComponent,
    TechnicianCalendarComponent,
    PartsReservationComponent
  ],
  imports: [
    BrowserModule,
    HttpClientModule,
    FormsModule
  ],
  providers: [],
  bootstrap: [AppComponent]
})
export class AppModule { }
