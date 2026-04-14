package com.example.wrap.client;
import com.example.wrap.dto.request.OllamaRequest;
import com.example.wrap.dto.request.WrapRequest;
import com.example.wrap.dto.response.OllamaResponse;
import com.example.wrap.dto.response.WrapResponse;
import com.example.wrap.exceptions.ExternalServiceException;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.*;
import org.springframework.stereotype.Component;
import org.springframework.web.client.RestTemplate;

@Slf4j
@Component
@RequiredArgsConstructor
public class WrapClient {

    private final RestTemplate restTemplate;

    @Value("${wrap.service.url}")
    private String serviceUrl;

    public WrapResponse generate(WrapRequest request) {
        try {
            log.info("Calling external ML service: {}", serviceUrl);

            OllamaRequest ollamaRequest = new OllamaRequest();
            ollamaRequest.setModel("local_agent");
            ollamaRequest.setPrompt(request.getPrompt());

            HttpHeaders headers = new HttpHeaders();
            headers.setContentType(MediaType.APPLICATION_JSON);

            HttpEntity<OllamaRequest> entity = new HttpEntity<>(ollamaRequest, headers);

            ResponseEntity<OllamaResponse> response = restTemplate.exchange(
                    serviceUrl + "/api/generate",
                    HttpMethod.POST,
                    entity,
                    OllamaResponse.class
            );

            if (response.getBody() == null) {
                throw new ExternalServiceException("Empty response from ML service");
            }

            WrapResponse wrapResponse = new WrapResponse();
            wrapResponse.setCode(response.getBody().getResponse());
            return wrapResponse;

        } catch (Exception ex) {
            log.error("Failed to connect to ML service at {}: {}", serviceUrl, ex.getMessage());
            throw new ExternalServiceException("Failed to call ML service", ex);
        }
    }
}