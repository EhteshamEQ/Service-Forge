package com.serviceforge.controller;

import com.serviceforge.dto.RequestText;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.http.MediaType;
import org.springframework.test.web.servlet.MockMvc;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

/** SEC-04: caller text echoed in 404 bodies is capped at 80 characters; everything else is unchanged. */
@SpringBootTest
@AutoConfigureMockMvc
class ErrorEchoCapTest {

    @Autowired
    private MockMvc mvc;

    @Test
    void capForEchoLeavesShortTextAndCutsLongText() {
        assertEquals("abc", RequestText.capForEcho("abc"));
        String exactly80 = "x".repeat(80);
        assertEquals(exactly80, RequestText.capForEcho(exactly80));
        assertEquals("x".repeat(80) + "...", RequestText.capForEcho("x".repeat(81)));
        assertEquals("null", RequestText.capForEcho(null));
        // a surrogate pair straddling the cut is dropped whole, never split
        String straddling = "x".repeat(79) + "😀" + "tail";
        assertEquals("x".repeat(79) + "...", RequestText.capForEcho(straddling));
    }

    @Test
    void veryLongPathIdIsEchoedOnlyUpToTheCap() throws Exception {
        String longId = "a".repeat(5000);
        mvc.perform(get("/api/parts/" + longId))
                .andExpect(status().isNotFound())
                .andExpect(jsonPath("$.message").value("No such identifier: " + "a".repeat(80) + "..."));
    }

    @Test
    void shortBadPathIdMessageIsUnchanged() throws Exception {
        mvc.perform(get("/api/parts/abc"))
                .andExpect(status().isNotFound())
                .andExpect(jsonPath("$.message").value("No such identifier: abc"));
    }

    @Test
    void veryLongBodyPartIdIsEchoedOnlyUpToTheCap() throws Exception {
        String longId = "b".repeat(5000);
        mvc.perform(post("/api/jobs/1/reservations").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"partId\":\"" + longId + "\",\"quantity\":1}"))
                .andExpect(status().isNotFound())
                .andExpect(jsonPath("$.message").value("No part with id " + "b".repeat(80) + "..."));
    }

    @Test
    void shortBodyPartIdMessageIsUnchanged() throws Exception {
        mvc.perform(post("/api/jobs/1/reservations").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"partId\":\"abc\",\"quantity\":1}"))
                .andExpect(status().isNotFound())
                .andExpect(jsonPath("$.message").value("No part with id abc"));
    }

    @Test
    void precedenceIsUnchangedBadQuantityStillBeats404() throws Exception {
        mvc.perform(post("/api/jobs/1/reservations").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"partId\":\"" + "c".repeat(500) + "\",\"quantity\":0}"))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.message").value(RequestText.QUANTITY_AT_LEAST_ONE));
    }
}
