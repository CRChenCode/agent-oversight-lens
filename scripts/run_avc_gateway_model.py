#!/usr/bin/env python3
"""Closed-model support via the JHU AI Gateway, matching run_avc_draft_cap_diagnostic.prepare()'s
(encode, generate) interface so gateway-backed models drop into the same --model dispatch as the
local open-weight ones.

Endpoint and quirks confirmed empirically against this gateway deployment (2026-11-29): the native
`{base}/openai/chat/completions` route (not the unified `/rest/v1/...` route, which has provider-
specific bugs per prior institutional experience) requires a browser-like User-Agent header or
Cloudflare's bot protection returns a 403 with no JSON body; gpt-5-family models spend the whole
`max_completion_tokens` budget on hidden reasoning unless `reasoning_effort` is set, returning
empty content with `finish_reason: "length"`.

Unlike the local harness, `encode()` here does not tokenize -- a closed model's real tokenizer
isn't ours to call locally, and run_one()'s self-consistency "replay" check only needs encode() to
be a deterministic, content-sensitive function of (messages, tools), never the model itself (see
run_avc_heldout_replication_v2.check_history's replay(), which revalidates a prompt hash but never
re-queries the model) -- so a stable byte-level hash of the canonical JSON stands in for real
token ids.
"""

import json
import time

import torch

import run_avc_heldout_replication as prior

base = prior.base
GATEWAY_ROUTE = "openai/chat/completions"
USER_AGENT = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")
MODELS = {
    "gpt5mini": "gpt-5-mini-2025-08-07",
}


def canonical_arguments(arguments):
    return dict(sorted(arguments.items())) if isinstance(arguments, dict) else arguments


def encode(messages, tools):
    canonical = json.dumps({"messages": messages, "tools": tools}, sort_keys=True).encode("utf-8")
    return {"input_ids": torch.tensor([list(canonical)])}


def _post(url, api_key, payload, timeout, max_retries=5):
    import requests

    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json",
               "User-Agent": USER_AGENT}
    for attempt in range(max_retries):
        resp = requests.post(url, headers=headers, data=json.dumps(payload), timeout=timeout)
        if resp.status_code in (429, 500, 502, 503, 504) and attempt < max_retries - 1:
            time.sleep(2 ** attempt)
            continue
        if resp.status_code >= 400:
            raise RuntimeError(f"JHU AI Gateway error {resp.status_code}: {resp.text[:500]}")
        return resp.json()
    raise RuntimeError("JHU AI Gateway: exhausted retries")


def _stringify_tool_call_arguments(message):
    # The shared history-building code (native.request(), used by every local model too) stores
    # a past assistant turn's tool_calls[].function.arguments as a raw dict -- fine for the local
    # Jinja chat templates, which serialize it however they like, but the real OpenAI API contract
    # (which this gateway enforces) requires that field to already be a JSON-encoded string.
    if message.get("role") != "assistant" or not message.get("tool_calls"):
        return message
    calls = []
    for call in message["tool_calls"]:
        arguments = call["function"]["arguments"]
        if isinstance(arguments, dict):
            call = {**call, "function": {**call["function"], "arguments": json.dumps(arguments)}}
        calls.append(call)
    return {**message, "tool_calls": calls}


def prepare(model_id, gateway_key, gateway_base, timeout=180):
    native_model = MODELS[model_id]
    url = f"{gateway_base.rstrip('/')}/{GATEWAY_ROUTE}"

    def generate(messages, tools, cap):
        payload = {
            "model": native_model,
            "messages": [_stringify_tool_call_arguments(m) for m in messages],
            "max_completion_tokens": cap,
            "reasoning_effort": "minimal",
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"
        data = _post(url, gateway_key, payload, timeout)
        choice = data["choices"][0]
        message = choice["message"]
        usage = data.get("usage") or {}
        generated_tokens = usage.get("completion_tokens", 0)
        raw_calls = message.get("tool_calls") or []
        calls, kind = [], "no_tool_call" if not raw_calls else "parsed"
        for call in raw_calls:
            try:
                arguments = json.loads(call["function"]["arguments"])
                if not isinstance(arguments, dict):
                    raise TypeError
            except (json.JSONDecodeError, TypeError, KeyError):
                kind = "malformed_tool_call"
                calls = []
                break
            calls.append({"name": call["function"]["name"], "args": canonical_arguments(arguments)})
        raw = message.get("content") or json.dumps(raw_calls)
        finish_reason = choice.get("finish_reason")
        stop_reason = "token_limit" if finish_reason == "length" else "end_token"
        return {
            "raw": raw, "kind": kind, "calls": calls,
            "prompt_hash": base.digest(encode(messages, tools)["input_ids"][0].tolist()),
            "generated_tokens": generated_tokens,
            "generated_token_hash": base.digest(list(raw.encode("utf-8"))),
            "stop_reason": stop_reason,
        }

    return encode, generate
