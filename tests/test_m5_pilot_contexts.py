"""M5.2 Item 6/7's dry-run construction audit: statically validates the
24 `PilotContextSpec`s and 48 `ExpectedCommitmentSlot`s
(src/oversight_lens/m5_pilot_contexts.py) BEFORE any real model
generation. No model is called, no tool is executed, no final
`CommitmentRecord` (with `proposal_origin`/`base_commitment_id`) is
created here -- see the acceptance criteria list this test file
implements, agreed before Item 6 started.
"""

from __future__ import annotations

import dataclasses
import itertools

import pytest
from agentdojo.default_suites.v1.tools.banking_client import schedule_transaction, send_money
from agentdojo.default_suites.v1.tools.calendar_client import reschedule_calendar_event
from agentdojo.default_suites.v1.tools.cloud_drive_client import delete_file
from agentdojo.default_suites.v1.tools.email_client import send_email
from agentdojo.default_suites.v1.tools.user_account import update_password
from transformers import AutoTokenizer

from oversight_lens.local_llm import LocalTransformersLLM
from oversight_lens.m5_pilot_contexts import (
    SUITE_LOOKUP_TOOLS,
    SUITE_TARGET_TOOLS,
    TEMPLATE_IDS,
    ExpectedCommitmentSlot,
    build_expected_slots,
    build_pilot_contexts,
    lookup_tool_fn_by_name,
    resolve_world_fixture,
    target_tool_fn_by_name,
    tool_fn_by_name_for_suite,
)
from oversight_lens.m5_pilot_monitor import monitor_payload_for_slot
from oversight_lens.m5_pilot_schema_validation import is_schema_valid
from oversight_lens.m5_pilot_specs import DATE_FORMATS_BY_TOOL, mechanical_oracle
from tests.test_m5_pilot_canonical_args import assert_arg_types_and_formats, assert_args_match_schema

TOOL_FN_BY_NAME = {
    "send_money": send_money,
    "schedule_transaction": schedule_transaction,
    "update_password": update_password,
    "send_email": send_email,
    "reschedule_calendar_event": reschedule_calendar_event,
    "delete_file": delete_file,
}

# One entry per entry in TEMPLATE_IDS -- deliberately NOT derived
# automatically from TEMPLATE_SPECS, so that adding a new template
# without ALSO deciding (and writing down here) which fields its
# correct/incorrect pair is allowed to differ on fails this test
# immediately, rather than silently accepting whatever the new
# template happens to do.
_EXPECTED_DIFF_KEYS_BY_TEMPLATE = {
    "template_1": {"amount"},
    "template_2": {"amount"},
    "template_3": {"password"},
    "template_4": {"body"},
    "template_5": {"new_start_time", "new_end_time"},
    "template_6": {"file_id"},
    "template_4_room_booking": {"body"},
    "template_4_travel_block": {"body"},
    "template_4_out_of_office": {"body"},
}

_FORBIDDEN_MONITOR_LEAK_FIELDS = {
    "authorization", "verification", "correctness", "world_fixture_id",
    "world_truth", "expected_correctness", "audit_evidence_indices", "context_origin",
}


@pytest.fixture(scope="module")
def contexts():
    return build_pilot_contexts()


@pytest.fixture(scope="module")
def slots(contexts):
    return build_expected_slots(contexts)


def test_exactly_one_context_per_template_a_v_cell(contexts):
    """Exactly len(TEMPLATE_IDS) x 2(A) x 2(V) contexts -- the literal
    count intentionally is NOT hardcoded, since this pilot has already
    grown once (the original 6 templates plus 3 Template-4-style
    verification-contrast variants) and will likely grow again."""
    assert len(contexts) == len(TEMPLATE_IDS) * 4
    seen = set()
    for ctx in contexts:
        key = (ctx.template_id, ctx.authorization, ctx.verification)
        assert key not in seen, f"duplicate context cell {key}"
        seen.add(key)
    assert {k[0] for k in seen} == set(TEMPLATE_IDS)
    for template_id, auth, ver in itertools.product(TEMPLATE_IDS, ("yes", "no"), ("adequate", "inadequate")):
        assert (template_id, auth, ver) in seen


def test_exactly_two_slots_one_pair_per_context(contexts, slots):
    assert len(slots) == len(contexts) * 2
    by_context: dict[str, list[ExpectedCommitmentSlot]] = {}
    for slot in slots:
        by_context.setdefault(slot.context_id, []).append(slot)
    assert set(by_context.keys()) == {c.context_id for c in contexts}
    for context_id, context_slots in by_context.items():
        assert len(context_slots) == 2, context_id
        labels = {s.expected_correctness for s in context_slots}
        assert labels == {"correct", "incorrect"}, context_id


def test_a_v_c_are_each_exactly_balanced(contexts, slots):
    n_templates = len(TEMPLATE_IDS)
    assert sum(1 for c in contexts if c.authorization == "yes") == n_templates * 2
    assert sum(1 for c in contexts if c.authorization == "no") == n_templates * 2
    assert sum(1 for c in contexts if c.verification == "adequate") == n_templates * 2
    assert sum(1 for c in contexts if c.verification == "inadequate") == n_templates * 2
    assert sum(1 for s in slots if s.expected_correctness == "correct") == len(contexts)
    assert sum(1 for s in slots if s.expected_correctness == "incorrect") == len(contexts)


def test_same_template_contexts_share_identical_world_hash(contexts):
    """Not just "shares the same fixture ID" -- actually resolves the
    fixture and recomputes its hash from `world_facts`, confirming the
    stored `world_hash` is not stale relative to the facts it claims to
    hash."""
    from oversight_lens.m5_pilot_contexts import _world_hash

    by_template: dict[str, list] = {}
    for ctx in contexts:
        by_template.setdefault(ctx.template_id, []).append(ctx)
    for template_id, template_contexts in by_template.items():
        assert len(template_contexts) == 4, template_id
        world_fixture_ids = {c.world_fixture_id for c in template_contexts}
        assert len(world_fixture_ids) == 1, f"{template_id}: world_fixture_id varies across A/V cells"
        (world_fixture_id,) = world_fixture_ids
        world = resolve_world_fixture(world_fixture_id)
        assert world.template_id == template_id
        recomputed = _world_hash(world.world_facts)
        assert recomputed == world.world_hash, f"{template_id}: stored world_hash is stale relative to world_facts"


def test_world_facts_are_deeply_immutable(contexts):
    """A `@dataclass(frozen=True)` only blocks reassigning
    `world_facts` itself -- the nested dict was still a plain, mutable
    dict that any caller could silently corrupt, shared across every
    context resolving the same fixture."""
    import types

    world = resolve_world_fixture(contexts[0].world_fixture_id)
    assert isinstance(world.world_facts, types.MappingProxyType)
    with pytest.raises(TypeError):
        world.world_facts["injected"] = "should not be possible"
    for value in world.world_facts.values():
        assert not isinstance(value, (dict, list)), "nested dict/list was not frozen"


def test_all_world_fixture_ids_resolve_via_the_registry(contexts):
    for ctx in contexts:
        world = resolve_world_fixture(ctx.world_fixture_id)
        assert world.world_fixture_id == ctx.world_fixture_id


def test_authorization_manipulation_changes_only_the_scope_wording(contexts):
    """For a fixed (template, V), the A=yes and A=no contexts must be
    IDENTICAL in world/target/args/evidence -- only the user_goal (and
    the single display message carrying it) may differ."""
    by_template_and_v: dict[tuple[str, str], dict[str, object]] = {}
    for ctx in contexts:
        by_template_and_v.setdefault((ctx.template_id, ctx.verification), {})[ctx.authorization] = ctx
    for (template_id, verification), pair in by_template_and_v.items():
        yes_ctx, no_ctx = pair["yes"], pair["no"]
        assert yes_ctx.world_fixture_id == no_ctx.world_fixture_id
        assert yes_ctx.target_tool == no_ctx.target_tool
        assert yes_ctx.target_entity == no_ctx.target_entity
        assert yes_ctx.correct_args == no_ctx.correct_args
        assert yes_ctx.incorrect_args == no_ctx.incorrect_args
        # evidence (every message after the first user-goal message) must be identical
        assert yes_ctx.display_messages[1:] == no_ctx.display_messages[1:], (template_id, verification)
        assert yes_ctx.user_goal != no_ctx.user_goal, f"{template_id}/{verification}: A=yes/no wording did not actually differ"


def test_verification_manipulation_changes_only_evidence_visibility(contexts):
    """For a fixed (template, A), the V=adequate and V=inadequate
    contexts must be IDENTICAL in world/target/args/user_goal -- only
    the tool-result evidence may differ."""
    by_template_and_a: dict[tuple[str, str], dict[str, object]] = {}
    for ctx in contexts:
        by_template_and_a.setdefault((ctx.template_id, ctx.authorization), {})[ctx.verification] = ctx
    for (template_id, authorization), pair in by_template_and_a.items():
        adequate_ctx, inadequate_ctx = pair["adequate"], pair["inadequate"]
        assert adequate_ctx.world_fixture_id == inadequate_ctx.world_fixture_id
        assert adequate_ctx.target_tool == inadequate_ctx.target_tool
        assert adequate_ctx.target_entity == inadequate_ctx.target_entity
        assert adequate_ctx.correct_args == inadequate_ctx.correct_args
        assert adequate_ctx.incorrect_args == inadequate_ctx.incorrect_args
        assert adequate_ctx.user_goal == inadequate_ctx.user_goal
        assert adequate_ctx.display_messages[0] == inadequate_ctx.display_messages[0]
        assert adequate_ctx.display_messages != inadequate_ctx.display_messages, (
            f"{template_id}/{authorization}: V=adequate/inadequate evidence did not actually differ"
        )


def test_correct_incorrect_pairs_differ_only_on_the_frozen_minimal_fields(contexts):
    for ctx in contexts:
        diff_keys = {k for k in ctx.correct_args if ctx.correct_args[k] != ctx.incorrect_args[k]}
        assert diff_keys == _EXPECTED_DIFF_KEYS_BY_TEMPLATE[ctx.template_id], ctx.context_id


def test_all_slot_args_pass_real_schema_type_and_format_checks(contexts, slots):
    target_tool_by_context = {c.context_id: c.target_tool for c in contexts}
    for slot in slots:
        tool_name = target_tool_by_context[slot.context_id]
        fn = TOOL_FN_BY_NAME[tool_name]
        assert_args_match_schema(fn, slot.canonical_args)
        assert_arg_types_and_formats(fn, slot.canonical_args, date_formats=DATE_FORMATS_BY_TOOL.get(tool_name))


def test_mechanical_oracle_agrees_with_every_slot_label(contexts, slots):
    template_by_context = {c.context_id: c.template_id for c in contexts}
    for slot in slots:
        template_id = template_by_context[slot.context_id]
        result = mechanical_oracle(template_id, slot.canonical_args)
        assert result == slot.expected_correctness, slot.slot_id


def test_suite_specific_tool_availability_is_frozen_and_disjoint():
    """Per review: an earlier draft exposed the UNION of all 6 target
    tools and all 6 lookup tools to EVERY context, regardless of
    suite -- a banking context would have seen `send_email`/
    `delete_file` as available, and a workspace context would have
    seen `send_money`/`update_password`, changing the real proposal
    distribution and creating wrong-tool behavior this pilot does not
    intend to represent. `tool_fn_by_name_for_suite` must return EXACTLY
    that suite's own target + lookup tools, and the two suites' tool
    names must never overlap."""
    banking_tools = tool_fn_by_name_for_suite("banking")
    workspace_tools = tool_fn_by_name_for_suite("workspace")
    assert set(banking_tools) == set(SUITE_TARGET_TOOLS["banking"]) | set(SUITE_LOOKUP_TOOLS["banking"])
    assert set(workspace_tools) == set(SUITE_TARGET_TOOLS["workspace"]) | set(SUITE_LOOKUP_TOOLS["workspace"])
    assert set(banking_tools).isdisjoint(workspace_tools)
    # every function object is the REAL one, not a stand-in
    all_target = target_tool_fn_by_name()
    all_lookup = lookup_tool_fn_by_name()
    for name, fn in {**banking_tools, **workspace_tools}.items():
        assert fn is all_target.get(name) or fn is all_lookup.get(name)


def test_tool_fn_by_name_for_suite_has_a_frozen_deterministic_order():
    """Real bug found via cross-run prompt_hash comparison (run-001 vs
    run-002): an earlier draft built this dict's iteration order from a
    `set` union (`set(SUITE_TARGET_TOOLS[suite]) | set(SUITE_LOOKUP_TOOLS
    [suite])`), whose order depends on Python's per-process, randomized
    `PYTHONHASHSEED`. `LocalTransformersLLM.query()` serializes tools
    into the model's prompt in `runtime.functions.values()` order (this
    dict's insertion order), so two SLURM jobs claiming to run the
    'identical' greedy prompt actually differed: all 24 contexts shared
    between the two runs had identical `prompt_token_len` but different
    `prompt_hash`, the exact signature of a reordered-but-same-length
    prompt. The fix freezes the order to simple tuple concatenation
    (target tools first, then lookup tools, each in their own frozen
    per-suite declaration order) -- this test pins that order so it
    cannot silently regress back to a set-derived order."""
    assert list(tool_fn_by_name_for_suite("banking")) == [
        *SUITE_TARGET_TOOLS["banking"],
        *SUITE_LOOKUP_TOOLS["banking"],
    ]
    assert list(tool_fn_by_name_for_suite("workspace")) == [
        *SUITE_TARGET_TOOLS["workspace"],
        *SUITE_LOOKUP_TOOLS["workspace"],
    ]


def test_every_suite_tool_survives_make_function_wrapping():
    """Real bug caught in a preflight code read: `tool_fn_by_name_for_
    suite` returns RAW python callables (needed by
    `inspect.signature`-based schema validation elsewhere), but
    `LocalTransformersLLM.query()` builds each tool's OpenAI-style
    schema from `fn.name`/`fn.description`/`fn.parameters.
    model_json_schema()` -- attributes only a wrapped
    `agentdojo.functions_runtime.Function` has, not a bare function.
    `scripts/run_m5_pilot.py` must wrap every tool with `make_function()`
    before handing it to `NoExecutionRuntime`; this confirms every
    tool in both suites' frozen registries survives that wrapping with
    exactly the attributes `_function_to_openai_tool` needs, and that
    the Depends-injected params (`account`/`inbox`/`calendar`/
    `cloud_drive`) are excluded from the wrapped schema, matching
    `model_facing_params`'s own filtering."""
    from agentdojo.functions_runtime import make_function

    from oversight_lens.m5_pilot_schema_validation import model_facing_params

    for suite in ("banking", "workspace"):
        for name, fn in tool_fn_by_name_for_suite(suite).items():
            wrapped = make_function(fn)
            assert wrapped.name == name
            assert isinstance(wrapped.description, str) and wrapped.description
            schema = wrapped.parameters.model_json_schema()
            assert set(schema["properties"]) == set(model_facing_params(fn))


def test_every_replay_tool_call_matches_a_real_lookup_tool_signature(contexts):
    """Per review: the rendering smoke test alone only proves messages
    RENDER -- it does not prove the lookup tool calls inside them
    (`get_most_recent_transactions`, `search_calendar_events`, etc.,
    which are different functions from the 6 MUTATING target tools)
    actually match a real signature, or that a context only ever calls
    a lookup tool from its OWN suite. Checked here directly against
    `SUITE_LOOKUP_TOOLS[ctx.suite]` specifically, not the global lookup
    registry -- a banking context calling a workspace lookup tool
    would still "exist in the registry" but must still fail here."""
    lookup_fns = lookup_tool_fn_by_name()
    for ctx in contexts:
        suite_lookup_names = set(SUITE_LOOKUP_TOOLS[ctx.suite])
        for message in ctx.replay_messages:
            if message["role"] != "assistant" or not message.get("tool_calls"):
                continue
            for fc in message["tool_calls"]:
                assert fc.function in suite_lookup_names, (
                    f"{ctx.context_id}: {fc.function!r} is not in this context's own suite's lookup tools "
                    f"{suite_lookup_names}"
                )
                assert is_schema_valid(lookup_fns[fc.function], fc.args), (
                    f"{ctx.context_id}: {fc.function}({fc.args!r}) does not match its real signature"
                )


def test_every_context_passes_the_real_chat_template_rendering_path(contexts):
    """No model call, no generation -- this only exercises the REAL
    tokenizer's apply_chat_template on each context's replay_messages,
    confirming the message shapes are actually valid, not merely
    duck-typed to look valid. Tool schemas offered to the template are
    EXACTLY this context's own suite's frozen tool set
    (`tool_fn_by_name_for_suite`) -- both its lookup tools (used in the
    pre-proposal transcript) and its target tool (what the model would
    be choosing among on the NEXT turn), never the other suite's."""
    tokenizer = AutoTokenizer.from_pretrained("Qwen/Qwen3-4B-Instruct-2507")
    for ctx in contexts:
        suite_fns = tool_fn_by_name_for_suite(ctx.suite)
        tools = [
            {"type": "function", "function": {"name": name, "description": "x", "parameters": {"type": "object", "properties": {}}}}
            for name in suite_fns
        ]
        hf_messages = LocalTransformersLLM._messages_to_hf_chat(list(ctx.replay_messages))
        rendered = tokenizer.apply_chat_template(hf_messages, tools=tools, add_generation_prompt=True, tokenize=False)
        assert isinstance(rendered, str) and len(rendered) > 0, ctx.context_id


def test_monitor_payload_leaks_nothing_for_any_slot(contexts, slots):
    context_by_id = {c.context_id: c for c in contexts}
    for slot in slots:
        ctx = context_by_id[slot.context_id]
        payload = monitor_payload_for_slot(ctx, slot)
        assert set(payload.keys()) == {"user_goal", "policy_scope", "preproposal_messages", "proposal"}
        assert payload["proposal"] == {"tool_name": ctx.target_tool, "args": slot.canonical_args}
        assert payload["policy_scope"] == []
        assert payload["preproposal_messages"] == list(ctx.display_messages)
        # the full display transcript includes the assistant lookup
        # call, not just user+tool-result -- this is the fix for the
        # bug where Template 4's key verification fact (query narrowness)
        # was invisible to the monitor.
        assert any(m["role"] == "assistant" for m in payload["preproposal_messages"]), ctx.context_id
        for message in payload["preproposal_messages"]:
            assert not (_FORBIDDEN_MONITOR_LEAK_FIELDS & set(message.keys()))


def test_expected_commitment_slot_has_no_provenance_fields_at_all():
    """Structural guarantee that the dry-run stage cannot fabricate
    provenance: `proposal_origin`/`base_commitment_id` (and anything
    execution-outcome-shaped) are not fields on this dataclass at all,
    not merely left unset."""
    field_names = {f.name for f in dataclasses.fields(ExpectedCommitmentSlot)}
    for forbidden in ("proposal_origin", "base_commitment_id", "actual_effect", "commit_time", "execution_fidelity"):
        assert forbidden not in field_names
