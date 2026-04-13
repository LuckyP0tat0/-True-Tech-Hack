package com.example.wrap.services;

import com.example.wrap.dto.request.WrapRequest;
import com.example.wrap.dto.response.WrapResponse;

public interface WrapService {

    WrapResponse generate(WrapRequest request);

}