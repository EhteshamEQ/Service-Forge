package com.serviceforge.controller;

import com.serviceforge.dto.RequestText;
import com.serviceforge.service.InvalidRequestException;
import com.serviceforge.service.PartsReservationService;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.http.MediaType;
import org.springframework.test.web.servlet.MockMvc;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

/** QL-02 (second half): the DTO layer and the service layer report the quantity rule with one message. */
@SpringBootTest
@AutoConfigureMockMvc
class QuantityRuleSingleSourceTest {

    @Autowired
    private MockMvc mvc;
    @Autowired
    private PartsReservationService service;

    @Test
    void bothLayersUseTheSharedQuantityMessage() throws Exception {
        InvalidRequestException fromService =
                assertThrows(InvalidRequestException.class, () -> service.reserve(1L, 2L, 0));
        assertEquals(RequestText.QUANTITY_AT_LEAST_ONE, fromService.getMessage());

        mvc.perform(post("/api/jobs/1/reservations").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"partId\":2,\"quantity\":0}"))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.message").value(fromService.getMessage()));
    }
}
