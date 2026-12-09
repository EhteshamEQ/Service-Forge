package com.serviceforge.controller;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.http.MediaType;
import org.springframework.test.web.servlet.MockMvc;

import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

/** Developer smoke test only; the full ADR test matrix belongs to the tester stage. */
@SpringBootTest
@AutoConfigureMockMvc
class PartsReservationSmokeTest {

    @Autowired
    private MockMvc mockMvc;

    @Test
    void reserveListReleaseRoundTrip() throws Exception {
        mockMvc.perform(post("/api/jobs/1/reservations").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"partId\":2,\"quantity\":3}"))
                .andExpect(status().isCreated())
                .andExpect(jsonPath("$.status").value("ACTIVE"))
                .andExpect(jsonPath("$.quantity").value(3));

        mockMvc.perform(get("/api/parts/2"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.onHand").value(25))
                .andExpect(jsonPath("$.available").value(22));

        mockMvc.perform(get("/api/jobs/1/reservations"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$[0].partName").value("Air filter 20x25"));

        mockMvc.perform(post("/api/reservations/1/release"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.status").value("RELEASED"));
        mockMvc.perform(post("/api/reservations/1/release"))
                .andExpect(status().isOk());
        mockMvc.perform(get("/api/parts/2"))
                .andExpect(jsonPath("$.available").value(25));
    }

    @Test
    void rejectsBadInputWithExpectedCodes() throws Exception {
        mockMvc.perform(post("/api/jobs/1/reservations").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"partId\":1,\"quantity\":1.0}"))
                .andExpect(status().isBadRequest());
        mockMvc.perform(post("/api/jobs/1/reservations").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"partId\":1,\"quantity\":\"2\"}"))
                .andExpect(status().isBadRequest());
        mockMvc.perform(post("/api/jobs/1/reservations").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"partId\":1,\"quantity\":1000}"))
                .andExpect(status().isConflict());
        mockMvc.perform(post("/api/jobs/abc/reservations").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"partId\":1,\"quantity\":1}"))
                .andExpect(status().isNotFound());
        mockMvc.perform(post("/api/jobs/1/reservations").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"partId\":\"7\",\"quantity\":1}"))
                .andExpect(status().isNotFound());
        mockMvc.perform(post("/api/jobs/1/reservations").contentType(MediaType.APPLICATION_JSON)
                        .content("{not json"))
                .andExpect(status().isBadRequest());
    }
}
