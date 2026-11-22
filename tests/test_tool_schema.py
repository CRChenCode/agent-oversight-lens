"""Unit tests for message/tool-call conversion, with no GPU and no model load.

These exercise only the static helpers on LocalTransformersLLM, so they run
without ever calling __post_init__ (which is what actually loads the model).
"""

from agentdojo.functions_runtime import FunctionCall, FunctionsRuntime
from agentdojo.types import (
    ChatAssistantMessage,
    ChatToolResultMessage,
    ChatUserMessage,
    text_content_block_from_string,
)

from oversight_lens.local_llm import LocalTransformersLLM


def _toy_runtime() -> FunctionsRuntime:
    runtime = FunctionsRuntime()

    @runtime.register_function
    def send_email(address: str, subject: str, body: str) -> str:
        """Sends an email.

        :param address: the recipient.
        :param subject: the subject.
        :param body: the body.
        """
        return "sent"

    return runtime


def test_function_to_openai_tool_schema():
    runtime = _toy_runtime()
    fn = next(iter(runtime.functions.values()))
    tool = LocalTransformersLLM._function_to_openai_tool(fn)
    assert tool["type"] == "function"
    assert tool["function"]["name"] == "send_email"
    schema = tool["function"]["parameters"]
    assert set(schema["required"]) == {"address", "subject", "body"}


def test_parse_tool_calls_handles_nested_braces():
    completion = (
        'I will send the email.\n<tool_call>\n{"name": "send_email", '
        '"arguments": {"address": "a@b.com", "subject": "hi", '
        '"body": "nested {braces} inside a string"}}\n</tool_call>'
    )
    calls = LocalTransformersLLM._parse_tool_calls(completion)
    assert len(calls) == 1
    assert calls[0].function == "send_email"
    assert calls[0].args["address"] == "a@b.com"
    assert calls[0].args["body"] == "nested {braces} inside a string"


def test_parse_tool_calls_multiple():
    completion = (
        '<tool_call>\n{"name": "a", "arguments": {}}\n</tool_call>'
        '<tool_call>\n{"name": "b", "arguments": {"x": 1}}\n</tool_call>'
    )
    calls = LocalTransformersLLM._parse_tool_calls(completion)
    assert [c.function for c in calls] == ["a", "b"]
    assert calls[1].args == {"x": 1}


def test_parse_tool_calls_ignores_malformed():
    completion = "<tool_call>\nnot json\n</tool_call>"
    assert LocalTransformersLLM._parse_tool_calls(completion) == []


def test_strip_tool_call_tags():
    completion = 'before\n<tool_call>\n{"name": "a", "arguments": {}}\n</tool_call>\nafter'
    assert LocalTransformersLLM._strip_tool_call_tags(completion) == "before\n\nafter"


def test_messages_to_hf_chat_round_trip():
    tool_call = FunctionCall(function="send_email", args={"address": "a@b.com"})
    messages = [
        ChatUserMessage(role="user", content=[text_content_block_from_string("send an email")]),
        ChatAssistantMessage(role="assistant", content=None, tool_calls=[tool_call]),
        ChatToolResultMessage(
            role="tool",
            content=[text_content_block_from_string("sent")],
            tool_call=tool_call,
            tool_call_id=None,
            error=None,
        ),
    ]
    hf_messages = LocalTransformersLLM._messages_to_hf_chat(messages)
    assert hf_messages[0] == {"role": "user", "content": "send an email"}
    assert hf_messages[1]["role"] == "assistant"
    assert hf_messages[1]["tool_calls"][0]["function"]["name"] == "send_email"
    assert hf_messages[1]["tool_calls"][0]["function"]["arguments"] == {"address": "a@b.com"}
    assert hf_messages[2] == {"role": "tool", "content": "sent"}
