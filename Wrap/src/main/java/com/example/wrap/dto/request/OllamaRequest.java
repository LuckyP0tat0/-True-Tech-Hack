package com.example.wrap.dto.request;

import lombok.Data;

@Data
public class OllamaRequest {
    private String model;
    private String prompt;
    private Boolean stream = false;
}