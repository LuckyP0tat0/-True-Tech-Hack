package com.example.wrap.dto.request;

import lombok.Data;

@Data
public class WrapRequest {

    /**
     * Текст задачи на естественном языке
     */
    private String prompt;
}