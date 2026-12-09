package com.serviceforge.controller;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.core.env.Environment;
import org.springframework.test.annotation.DirtiesContext;
import org.springframework.test.context.TestPropertySource;
import org.springframework.test.web.servlet.MockMvc;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.options;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.header;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

/**
 * QL-03 / SEC-06 / RM-01: the CORS origin comes from {@code serviceforge.cors.allowed-origin}, an
 * unlisted Origin cannot reach {@code release}, and the backend binds to loopback only.
 * The test property gives this class its own context; it is discarded afterwards.
 */
@SpringBootTest
@AutoConfigureMockMvc
@TestPropertySource(properties = "serviceforge.cors.allowed-origin=http://configured.example")
@DirtiesContext(classMode = DirtiesContext.ClassMode.AFTER_CLASS)
class CorsConfigTest {

    private static final String CONFIGURED = "http://configured.example";
    private static final String UNLISTED = "http://evil.example";

    @Autowired
    private MockMvc mvc;
    @Autowired
    private Environment environment;

    @Test
    void configuredOriginIsAllowed() throws Exception {
        mvc.perform(get("/api/parts").header("Origin", CONFIGURED))
                .andExpect(status().isOk())
                .andExpect(header().string("Access-Control-Allow-Origin", CONFIGURED));
    }

    @Test
    void theHardcodedDefaultOriginIsNoLongerAllowedWhenTheSettingChanges() throws Exception {
        mvc.perform(get("/api/parts").header("Origin", "http://localhost:4200"))
                .andExpect(status().isForbidden());
    }

    @Test
    void preflightForPutIsRejectedBecauseNoEndpointUsesIt() throws Exception {
        mvc.perform(options("/api/parts").header("Origin", CONFIGURED)
                        .header("Access-Control-Request-Method", "PUT"))
                .andExpect(status().isForbidden());
    }

    @Test
    void releaseFromAnUnlistedOriginIsRejectedAndChangesNothing() throws Exception {
        mvc.perform(post("/api/jobs/2/reservations").header("Origin", CONFIGURED)
                        .contentType("application/json").content("{\"partId\":2,\"quantity\":3}"))
                .andExpect(status().isCreated());
        mvc.perform(get("/api/jobs/2/reservations"))
                .andExpect(jsonPath("$[0].status").value("ACTIVE"));
        Integer reservationId = com.jayway.jsonpath.JsonPath.read(
                mvc.perform(get("/api/jobs/2/reservations")).andReturn().getResponse().getContentAsString(),
                "$[0].id");

        mvc.perform(post("/api/reservations/" + reservationId + "/release").header("Origin", UNLISTED))
                .andExpect(status().isForbidden());

        mvc.perform(get("/api/jobs/2/reservations"))
                .andExpect(jsonPath("$[0].status").value("ACTIVE"));
        mvc.perform(get("/api/parts/2"))
                .andExpect(jsonPath("$.available").value(22));
    }

    @Test
    void backendListensOnLoopbackOnly() {
        assertEquals("127.0.0.1", environment.getProperty("server.address"));
    }
}
