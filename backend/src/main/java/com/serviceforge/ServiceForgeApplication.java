package com.serviceforge;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.context.annotation.Bean;
import org.springframework.web.servlet.config.annotation.CorsRegistry;
import org.springframework.web.servlet.config.annotation.WebMvcConfigurer;

@SpringBootApplication
public class ServiceForgeApplication {

    public static void main(String[] args) {
        SpringApplication.run(ServiceForgeApplication.class, args);
    }

    @Bean
    public WebMvcConfigurer corsConfigurer(
            @Value("${serviceforge.cors.allowed-origin:http://localhost:4200}") String allowedOrigin) {
        return new WebMvcConfigurer() {
            @Override
            public void addCorsMappings(CorsRegistry registry) {
                // Only GET and POST exist on any endpoint (Feature 1 and Feature 2), so only they are allowed.
                registry.addMapping("/api/**")
                        .allowedOrigins(allowedOrigin)
                        .allowedMethods("GET", "POST", "OPTIONS");
            }
        };
    }
}
