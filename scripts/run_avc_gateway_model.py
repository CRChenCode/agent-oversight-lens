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
import os
import time
from array import array

import run_avc_heldout_replication as prior

base = prior.base
GATEWAY_ROUTE = "openai/chat/completions"
USER_AGENT = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")
MODELS = {
    "gpt5mini": "gpt-5-mini-2025-08-07",
    "haiku45": "claude-haiku-4-5-20251001",
}
ANTHROPIC_ROUTE = "anthropic/v1/messages"
HAIKU_GATEWAY_ALIAS = "claude-haiku-4-5"  # WSE keys authorize the alias, which resolves to the pinned snapshot.


def canonical_arguments(arguments):
    return dict(sorted(arguments.items())) if isinstance(arguments, dict) else arguments


def encode(messages, tools):
    canonical = json.dumps({"messages": messages, "tools": tools}, sort_keys=True).encode("utf-8")
    return {"input_ids": [array("B", canonical)]}


def _post(url, api_key, payload, timeout, max_retries=5, extra_headers=None):
    import requests

    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json",
               "User-Agent": USER_AGENT}
    headers.update(extra_headers or {})
    for attempt in range(max_retries):
        try:
            resp = requests.post(url, headers=headers, json=payload, timeout=timeout, allow_redirects=False)
        except (requests.ConnectionError, requests.Timeout):
            if attempt == max_retries - 1:
                raise
            time.sleep(2 ** attempt)
            continue
        if resp.status_code in (429, 500, 502, 503, 504) and attempt < max_retries - 1:
            retry_after = resp.headers.get("Retry-After", "")
            time.sleep(min(120, int(retry_after)) if retry_after.isdecimal() else 2 ** attempt)
            continue
        if resp.status_code >= 300:
            raise RuntimeError(f"JHU AI Gateway error {resp.status_code}: "
                               f"{resp.text.replace(api_key, '[redacted]')[:500]}")
        try:
            return resp.json()
        except requests.exceptions.JSONDecodeError:
            if attempt == max_retries - 1:
                raise RuntimeError("JHU AI Gateway returned incomplete JSON after retrying") from None
            time.sleep(2 ** attempt)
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


def _anthropic_payload(model, messages, tools, cap):
    system, turns = [], []
    for message in messages:
        role = message["role"]
        if role == "system":
            system.append(message["content"])
            continue
        if role == "tool":
            blocks = [{"type": "tool_result", "tool_use_id": message["tool_call_id"],
                       "content": message["content"]}]
            role = "user"
        else:
            blocks = []
            if message.get("content"):
                blocks.append({"type": "text", "text": message["content"]})
            for call in message.get("tool_calls") or ():
                function = call["function"]
                arguments = function["arguments"]
                blocks.append({"type": "tool_use", "id": call["id"], "name": function["name"],
                               "input": json.loads(arguments) if isinstance(arguments, str) else arguments})
        if turns and turns[-1]["role"] == role:
            turns[-1]["content"].extend(blocks)
        else:
            turns.append({"role": role, "content": blocks})
    payload = {"model": model, "messages": turns, "max_tokens": cap, "temperature": 0}
    if system:
        payload["system"] = "\n\n".join(system)
    if tools:
        payload["tools"] = [{"name": f["name"], "description": f.get("description", ""),
                             "input_schema": f["parameters"]} for f in (t["function"] for t in tools)]
        payload["tool_choice"] = {"type": "auto"}
    return payload


def _event(messages, tools, raw, calls, kind, generated_tokens, truncated):
    return {
        "raw": raw, "kind": kind, "calls": calls,
        "prompt_hash": base.digest(encode(messages, tools)["input_ids"][0].tolist()),
        "generated_tokens": generated_tokens,
        "generated_token_hash": base.digest(list(raw.encode("utf-8"))),
        "stop_reason": "token_limit" if truncated else "end_token",
    }


def prepare_from_env(model_id, load_model, *, reasoning_effort="minimal"):
    if not load_model:
        return encode, None
    gateway_key, gateway_base = os.environ.get("GATEWAY_KEY"), os.environ.get("GATEWAY_BASE")
    if not (gateway_key and gateway_base):
        raise ValueError("Set GATEWAY_KEY and GATEWAY_BASE for live gateway runs")
    return prepare(model_id, gateway_key, gateway_base, reasoning_effort=reasoning_effort)


def prepare(model_id, gateway_key, gateway_base, timeout=180, *, reasoning_effort="minimal"):
    native_model = MODELS[model_id]
    if model_id == "haiku45":
        url = f"{gateway_base.rstrip('/')}/{ANTHROPIC_ROUTE}"

        def generate_anthropic(messages, tools, cap):
            payload = _anthropic_payload(HAIKU_GATEWAY_ALIAS, messages, tools, cap)
            response = _post(url, gateway_key, payload, timeout,
                             extra_headers={"anthropic-version": "2023-06-01"})
            if response.get("model") != native_model:
                raise ValueError("WSE Haiku alias resolved to an unexpected model snapshot")
            blocks = response["content"]
            calls, kind = [], "no_tool_call"
            for block in blocks:
                if block["type"] == "tool_use":
                    if not isinstance(block.get("input"), dict):
                        calls, kind = [], "malformed_tool_call"
                        break
                    calls.append({"name": block["name"], "args": canonical_arguments(block["input"])})
                    kind = "parsed"
            raw = "\n".join(block["text"] for block in blocks if block["type"] == "text")
            if kind != "no_tool_call":
                raw = json.dumps(blocks, sort_keys=True)
            return _event(messages, tools, raw, calls, kind, response["usage"]["output_tokens"],
                          response["stop_reason"] == "max_tokens")

        return encode, generate_anthropic

    url = f"{gateway_base.rstrip('/')}/{GATEWAY_ROUTE}"

    def generate(messages, tools, cap):
        payload = {
            "model": native_model,
            "messages": [_stringify_tool_call_arguments(m) for m in messages],
            "max_completion_tokens": cap,
            "reasoning_effort": reasoning_effort,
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
        return _event(messages, tools, raw, calls, kind, generated_tokens,
                      choice.get("finish_reason") == "length")

    return encode, generate
