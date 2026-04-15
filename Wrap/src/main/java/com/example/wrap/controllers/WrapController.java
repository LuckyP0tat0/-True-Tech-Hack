package com.example.wrap.controllers;

import com.example.wrap.dto.request.WrapRequest;
import com.example.wrap.dto.response.WrapResponse;
import com.example.wrap.services.WrapService;
import lombok.RequiredArgsConstructor;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/wrap")
@RequiredArgsConstructor
public class WrapController {

    private final WrapService wrapService;

    @PostMapping("/generate")
    public ResponseEntity<WrapResponse> generate(
            @RequestBody WrapRequest request
    ) {

        WrapResponse response = wrapService.generate(request);

        return ResponseEntity.ok(response);
    }
}