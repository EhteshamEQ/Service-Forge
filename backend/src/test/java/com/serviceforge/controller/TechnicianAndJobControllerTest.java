package com.serviceforge.controller;

import com.serviceforge.model.Job;
import com.serviceforge.model.JobStatus;
import com.serviceforge.model.Technician;
import com.serviceforge.service.TechnicianAvailabilityService;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.WebMvcTest;
import org.springframework.boot.test.mock.mockito.MockBean;
import org.springframework.test.web.servlet.MockMvc;

import java.time.LocalDateTime;
import java.util.List;
import java.util.Optional;

import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

@WebMvcTest({JobController.class, TechnicianController.class})
class TechnicianAndJobControllerTest {

    @Autowired
    private MockMvc mockMvc;

    @MockBean
    private TechnicianAvailabilityService availabilityService;

    @Test
    void listsTechnicians() throws Exception {
        when(availabilityService.getAllTechnicians())
                .thenReturn(List.of(new Technician(1L, "Jordan Reyes", "North")));

        mockMvc.perform(get("/api/technicians"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$[0].id").value(1))
                .andExpect(jsonPath("$[0].name").value("Jordan Reyes"))
                .andExpect(jsonPath("$[0].region").value("North"));
    }

    @Test
    void returnsTechnicianById() throws Exception {
        when(availabilityService.findTechnician(1L))
                .thenReturn(Optional.of(new Technician(1L, "Jordan Reyes", "North")));

        mockMvc.perform(get("/api/technicians/1"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.id").value(1))
                .andExpect(jsonPath("$.name").value("Jordan Reyes"));
    }

    @Test
    void returnsNotFoundForUnknownTechnician() throws Exception {
        when(availabilityService.findTechnician(999L)).thenReturn(Optional.empty());

        mockMvc.perform(get("/api/technicians/999"))
                .andExpect(status().isNotFound())
                .andExpect(jsonPath("$.message").value("No technician with id 999"));
    }

    @Test
    void returnsJobsForKnownTechnician() throws Exception {
        LocalDateTime start = LocalDateTime.of(2030, 6, 15, 9, 0);
        Job job = new Job(7L, 1L, "Acme Corp", start, start.plusHours(1), JobStatus.SCHEDULED);
        when(availabilityService.findTechnician(1L))
                .thenReturn(Optional.of(new Technician(1L, "Jordan Reyes", "North")));
        when(availabilityService.getJobsForTechnician(1L)).thenReturn(List.of(job));

        mockMvc.perform(get("/api/technicians/1/jobs"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$[0].id").value(7))
                .andExpect(jsonPath("$[0].customerName").value("Acme Corp"))
                .andExpect(jsonPath("$[0].status").value("SCHEDULED"));
    }

    @Test
    void returnsNotFoundInsteadOfJobsForUnknownTechnician() throws Exception {
        when(availabilityService.findTechnician(999L)).thenReturn(Optional.empty());

        mockMvc.perform(get("/api/technicians/999/jobs"))
                .andExpect(status().isNotFound())
                .andExpect(jsonPath("$.message").value("No technician with id 999"));

        verify(availabilityService).findTechnician(999L);
    }

    @Test
    void booksJobAndReturnsCreatedResource() throws Exception {
        LocalDateTime start = LocalDateTime.of(2030, 6, 15, 16, 15);
        Job job = new Job(7L, 1L, "New Customer", start, start.plusHours(1), JobStatus.SCHEDULED);
        when(availabilityService.bookJob(1L, "New Customer", start, start.plusHours(1))).thenReturn(job);

        mockMvc.perform(post("/api/jobs")
                        .contentType("application/json")
                        .content("""
                                {
                                  "technicianId": 1,
                                  "customerName": "New Customer",
                                  "startTime": "2030-06-15T16:15:00",
                                  "endTime": "2030-06-15T17:15:00"
                                }
                                """))
                .andExpect(status().isCreated())
                .andExpect(jsonPath("$.id").value(7))
                .andExpect(jsonPath("$.customerName").value("New Customer"));
    }

    @Test
    void returnsNotFoundWhenBookingForUnknownTechnician() throws Exception {
        LocalDateTime start = LocalDateTime.of(2030, 6, 15, 16, 15);
        when(availabilityService.bookJob(999L, "New Customer", start, start.plusHours(1)))
                .thenThrow(new IllegalArgumentException("No technician with id 999"));

        mockMvc.perform(post("/api/jobs")
                        .contentType("application/json")
                        .content("""
                                {
                                  "technicianId": 999,
                                  "customerName": "New Customer",
                                  "startTime": "2030-06-15T16:15:00",
                                  "endTime": "2030-06-15T17:15:00"
                                }
                                """))
                .andExpect(status().isNotFound())
                .andExpect(jsonPath("$.message").value("No technician with id 999"));
    }

    @Test
    void returnsConflictWhenBookingOverlaps() throws Exception {
        LocalDateTime start = LocalDateTime.of(2030, 6, 15, 9, 0);
        when(availabilityService.bookJob(1L, "Conflicting Customer", start, start.plusHours(1)))
                .thenThrow(new IllegalStateException("Technician Jordan Reyes has a conflicting job during that time window"));

        mockMvc.perform(post("/api/jobs")
                        .contentType("application/json")
                        .content("""
                                {
                                  "technicianId": 1,
                                  "customerName": "Conflicting Customer",
                                  "startTime": "2030-06-15T09:00:00",
                                  "endTime": "2030-06-15T10:00:00"
                                }
                                """))
                .andExpect(status().isConflict())
                .andExpect(jsonPath("$.message").value(
                        "Technician Jordan Reyes has a conflicting job during that time window"));
    }

    @ParameterizedTest
    @ValueSource(strings = {
            "{\"customerName\":\"Customer\",\"startTime\":\"2030-06-15T09:00:00\",\"endTime\":\"2030-06-15T10:00:00\"}",
            "{\"technicianId\":1,\"customerName\":\" \",\"startTime\":\"2030-06-15T09:00:00\",\"endTime\":\"2030-06-15T10:00:00\"}",
            "{\"technicianId\":1,\"customerName\":\"Customer\",\"endTime\":\"2030-06-15T10:00:00\"}",
            "{\"technicianId\":1,\"customerName\":\"Customer\",\"startTime\":\"2030-06-15T09:00:00\"}"
    })
    void rejectsRequestsMissingRequiredFieldsOrCustomerName(String requestBody) throws Exception {
        mockMvc.perform(post("/api/jobs")
                        .contentType("application/json")
                        .content(requestBody))
                .andExpect(status().isBadRequest());

        verifyNoInteractions(availabilityService);
    }
}
