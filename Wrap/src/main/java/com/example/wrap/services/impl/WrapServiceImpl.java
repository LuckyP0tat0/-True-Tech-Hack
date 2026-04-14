package com.example.wrap.services.impl;

import com.example.wrap.client.WrapClient;
import com.example.wrap.dto.request.WrapRequest;
import com.example.wrap.dto.response.WrapResponse;
import com.example.wrap.services.WrapService;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Service;

@Slf4j
@Service
@RequiredArgsConstructor
public class WrapServiceImpl implements WrapService {

    private final WrapClient wrapClient;

    @Override
    public WrapResponse generate(WrapRequest request) {

        log.info("Processing request");

        WrapResponse response = wrapClient.generate(request);

        log.info("Processing finished");

        return response;
    }
}