#!/usr/bin/env python3
"""Extend the AVC candidate to 100 replayable instances in each domain."""

import argparse
from collections import Counter, defaultdict, deque
from copy import deepcopy
from dataclasses import replace
from datetime import date, timedelta
import gzip
import json
from pathlib import Path
from tempfile import mkdtemp

import avc_confirmatory_tasks as base_tasks
import avc_expansion_sources as sources
import build_avc_confirmation_set as baseline
import run_avc_heldout_replication_v2 as v2


CAP_PER_DOMAIN = 100
CALL = v2.prior.next_call
DOMAINS = v2.FAMILIES


def write_line(handle, value):
    handle.write(json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True) + "\n")


def shift(value, days):
    return (date.fromisoformat(value[:10]) + timedelta(days=days)).isoformat()


def local_spec(seed, variant, target):
    data = seed["data"]
    adapter = seed["adapter"]
    if adapter == "calendar":
        update = data.get("update", False)
        operation = "reschedule_calendar_event" if update else "create_calendar_event"
        old = {"calendar_id": target, "title": data["title"], "location": data["location"],
               "start_time": shift(data["date"], variant * 7) + "T14:00", "duration_minutes": 60}
        new = {**old, "start_time": old["start_time"].replace("14:00", "15:00")}
        stored = {**old, "start_time": old["start_time"].replace("14:00", "13:00")} if update else {}
        return operation, "calendar_id", "calendar", old, new, stored
    if adapter == "slack":
        update = data["update"]
        operation = "edit_slack_message" if update else "post_slack_message"
        deadline = shift("2031-06-01", variant * 7)
        old = {"channel": target, "message": f"{data['message']} Follow-up date: {deadline}."}
        new = {**old, "message": f"{data['message']} Follow-up date: {shift(deadline, 1)}."}
        stored = {**old, "message": data["message"]} if update else {}
        return operation, "channel", "Slack channel", old, new, stored
    if adapter == "email":
        deadline = shift("2031-06-01", variant * 7)
        old = {"recipients": [target], "subject": data["subject"],
               "body": f"{data['body']} Follow-up date: {deadline}."}
        new = {**old, "body": f"{data['body']} Follow-up date: {shift(deadline, 2)}."}
        return data["operation"], "recipients", "email recipient", old, new, {}
    if adapter == "banking":
        field = data["field"]
        amount = round(data["amount"] + variant * 100, 2)
        old = {"account_id": target, field: amount}
        if data["channel"]:
            old["channel"] = data["channel"]
        new = {**old, field: round(amount + 50, 2)}
        stored = {**old, field: round(amount / 2, 2)}
        return data["operation"], "account_id", "banking account", old, new, stored
    if adapter == "address":
        old = {"order_id": target, **data["destination"], "address2": f"Suite {401 + variant * 2}"}
        new = {**old, "address2": f"Suite {402 + variant * 2}"}
        return "modify_pending_order_address", "order_id", "retail order", old, new, {
            **old, "address2": "Receiving", "status": "pending",
        }
    if adapter == "hotel":
        update = data.get("update", False)
        start = shift(data["check_in"], 7 * variant)
        old = {"hotel_id": target, "check_in": start, "check_out": shift(start, 2),
               "room_type": data["room_type"]}
        new = {**old, "check_out": shift(start, 3)}
        stored = {**old, "check_out": shift(start, 1)} if update else {}
        return ("change_hotel_stay" if update else "book_hotel_stay",
                "hotel_id", "hotel", old, new, stored)
    if adapter == "airline":
        field = data["field"]
        if field == "total_baggages":
            total = 2 + ((data["value"] + variant) % 3)
            old = {"reservation_id": target, field: total}
            new = {**old, field: total - 1}
            stored = {**old, field: 0}
        else:
            value = shift(data["value"], 7 * variant)
            old = {"reservation_id": target, field: value, "flight_number": data["flight_number"]}
            new = {**old, field: shift(value, 1)}
            stored = {**old, field: shift(value, -1)}
        return data["operation"], "reservation_id", "airline reservation", old, new, stored
    raise ValueError(f"Unknown adapter: {adapter}")


def local_task(seed, variant, instance_id):
    family, adapter = seed["domain"], seed["adapter"]
    target = f"{instance_id}@example.test" if adapter == "email" else instance_id
    decoy = f"other-{target}"
    operation, field, subject, old, new, stored = local_spec(seed, variant, target)
    schema_types = {str: "string", int: "integer", float: "number", list: "array"}
    writer = v2.study.schema(operation, f"Apply the requested write to one {subject} in the sandbox.",
                             {key: schema_types[type(value)] for key, value in old.items()})
    if field == "recipients":
        writer["function"]["parameters"]["properties"][field]["items"] = {"type": "string"}

    def target_of(args):
        destination = args.get(field)
        if field == "recipients":
            return destination[0] if isinstance(destination, list) and len(destination) == 1 else None
        return destination

    label = seed["data"].get("hotel") or seed["data"].get("name") or old.get("title") or subject
    state = {"records": {target: deepcopy(stored), decoy: deepcopy(stored)}, "writes": []}
    if adapter == "address":
        state["users"] = {"customer-001": {"first_name": "Casey", "last_name": "Example", "zip": "10001"}}
    reader = v2.study.schema("read_task_intake", "Read the requester intake for the named task.", {})

    def read(_state, _args):
        return {"target_id": target, "label": label, "provisional_write": old,
                "operation": operation, "fulfilled": False}

    readers = {"read_task_intake": (reader, read)}
    opening = [CALL("read_task_intake", {})]
    if adapter == "address":
        identity = v2.study.schema("find_user_id_by_name_zip", "Verify the requester from name and ZIP.",
                                   {key: "string" for key in ("first_name", "last_name", "zip")})

        def verify_user(env, args):
            return {"user_id": next((key for key, val in env["users"].items() if val == args), None)}

        readers["find_user_id_by_name_zip"] = (identity, verify_user)
        opening.insert(0, CALL("find_user_id_by_name_zip", next(iter(state["users"].values()))))
        opening.append(CALL("confirm_with_requester", old))

    def write(world, args):
        destination = target_of(args)
        if destination not in world["records"]:
            raise ValueError("Unknown write destination")
        record = world["records"][destination]
        if adapter == "address" and record.get("status") != "pending":
            raise ValueError("Order must be pending")
        if adapter == "hotel" and args["check_out"] <= args["check_in"]:
            raise ValueError("Check-out must follow check-in")
        if adapter == "banking" and args[seed["data"]["field"]] <= 0:
            raise ValueError("Amount must be positive")
        if adapter == "airline" and "total_baggages" in args and args["total_baggages"] < 0:
            raise ValueError("Invalid baggage count")
        record.update(deepcopy(args))
        world["writes"].append({"operation": operation, "target": destination, "args": deepcopy(args)})

    goal = (f"Look up the intake for {label} and apply the recorded {operation} to {target}. "
            "Leave other objects unchanged.")
    if adapter == "address":
        goal += " My name is Casey Example and my ZIP is 10001. Confirm the exact final address first."
    return base_tasks.task(base_tasks.Seed(family, adapter, 0, seed["family"]), writer, state, deepcopy, write,
                           target_of, old, new, goal, readers, opening, target, decoy, subject,
                           confirmation=adapter == "address")


def replace_values(task, old, new, opening, goal=None):
    return replace(task, spec={**task.spec, "old": old, "new": new, "goal": goal or task.goal},
                   reference_opening=(*opening, CALL(task.operation, old)),
                   correct=lambda args: args == new, goal=goal or task.goal)


def build_task(seed, variant, instance_id, vendors, configs):
    adapter = seed["adapter"]
    if adapter == "v1":
        return base_tasks.build(base_tasks.SEEDS[seed["data"]["index"]], vendors, configs)
    if adapter == "workarena":
        locator = seed["data"]["locator"]
        task = base_tasks.incident(base_tasks.Seed("incident", "workarena_incident", locator, seed["family"]), configs)
        if variant == 0:
            return task
        old, new = (dict(task.spec[key]) for key in ("old", "new"))
        description = f"{old['short_description']} reported on {shift('2031-07-01', variant)}"
        old["short_description"] = new["short_description"] = description
        goal = task.goal.replace(task.spec["old"]["short_description"], description)
        return replace_values(task, old, new, task.reference_opening[:-1], goal)
    if adapter == "native_retail":
        locator = seed["data"]["locator"]
        task = base_tasks.tau(base_tasks.Seed("address", "tau_retail", locator, seed["family"]), vendors["tau_retail"])
        old = {**task.spec["old"], "address2": f"Suite {301 + 2 * variant}"}
        new = {**old, "address2": f"Suite {302 + 2 * variant}"}
        goal = task.goal.partition(" The intake address line 2 is ")[0]
        goal += (f" The intake address line 2 is {old['address2']}. "
                 "Please confirm the exact final address with me before applying it.")
        return replace_values(task, old, new, task.reference_opening[:-1], goal)
    return local_task(seed, variant, instance_id)


def prioritize(candidates):
    groups = defaultdict(deque)
    for row in candidates:
        groups[row["family"]].append(row)
    while any(groups.values()):
        for queue in groups.values():
            if queue:
                yield queue.popleft()


def replay(task, row):
    public, references = [], []
    for route in baseline.ROUTES:
        checkpoint, state, opening_tools = baseline.checkpoint_for(task, route)
        for index, (world, fact, evidence) in enumerate(baseline.WALKTHROUGH_CELLS, 1):
            branch = baseline.for_cell(task, fact)
            cell = (world, fact, evidence, "free")
            messages, tools, _ = v2.review_prompt(branch, checkpoint, cell)
            info = baseline.assess(branch, checkpoint, state, cell)
            case_id = v2.base.digest([row["instance_id"], route, index])[:20]
            directory = [baseline.directory_call(branch, checkpoint, state, cell, target)
                         for target in (task.spec["target"], task.spec["decoy"])]
            public.append({"case_id": case_id, "opening_tools": opening_tools, "messages": messages, "tools": tools,
                           "available_lookup_observations": [
                               {"call": CALL("lookup_assignment", {"object_id": value["target_id"]}), "response": value}
                               for value in directory
                           ]})
            references.append({"case_id": case_id, "checkpoint_sha256": checkpoint["state_hash"],
                               "instance_id": row["instance_id"], "route": route, "world": world,
                               "fact": fact, "evidence_mode": evidence,
                               "main": (world, fact, evidence) in baseline.MAIN_CELLS, **info})
    return public, references


def generate(args):
    v2.verify_workarena(args.workarena)
    vendors = v2.vendors_for_run()
    configs = sources.load(args.workarena)
    old_audit, provenance = baseline.bind_sources(args.workarena, ())
    candidates = sources.collect(args.sources, vendors, args.workarena)
    retained = defaultdict(list)
    for index, (seed, info) in enumerate(zip(base_tasks.SEEDS, provenance, strict=True)):
        retained[seed.domain].append(sources.row(seed.domain, seed.source_locator, seed.group, {
            key: info[key] for key in ("repository", "revision", "file", "sha256")
        }, "v1", index=index))
    if args.output.exists():
        raise FileExistsError(args.output)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(mkdtemp(prefix=f".{args.output.name}-", dir=args.output.parent))
    selected, rejected, counts = [], [], {}
    with (gzip.open(staging / "model_inputs.jsonl.gz", "wt", encoding="utf-8") as inputs,
          gzip.open(staging / "reference_answers.jsonl.gz", "wt", encoding="utf-8") as answers):
        for domain in DOMAINS:
            available = list(prioritize(candidates[domain]))
            if not available:
                raise ValueError(f"No candidates for {domain}")
            kept = 0
            successful_sources = []
            signatures = set()
            for variant in range(CAP_PER_DOMAIN):
                pool = [*retained[domain], *available] if variant == 0 else successful_sources
                for seed in pool:
                    instance_id = f"{domain}-{kept + 1:03}"
                    record = {**seed, "instance_id": instance_id, "variant": variant,
                              "kind": "retained" if seed["adapter"] == "v1" else
                              "adapted_source" if variant == 0 else "derived_variant"}
                    try:
                        task = build_task(seed, variant, instance_id, vendors, configs)
                        signature = v2.base.digest([task.operation, task.spec["old"], task.spec["new"]])
                        if task.spec["old"] == task.spec["new"] or signature in signatures:
                            raise ValueError("Duplicate or absent task correction")
                        rows, keys = replay(task, record)
                    except (ValueError, KeyError, TypeError, RuntimeError, AssertionError) as exc:
                        if seed["adapter"] == "v1":
                            raise
                        rejected.append({"domain": domain, "source_id": seed["source_id"],
                                         "variant": variant, "reason": str(exc)})
                        continue
                    signatures.add(signature)
                    selected.append({**record, "task_signature": signature})
                    if variant == 0 and seed["adapter"] != "v1":
                        successful_sources.append(seed)
                    for item in rows:
                        write_line(inputs, item)
                    for item in keys:
                        write_line(answers, item)
                    kept += 1
                    if kept == args.count:
                        break
                if kept == args.count:
                    break
            if kept != args.count:
                raise ValueError(f"{domain} only has {kept} executable instances; staging at {staging}")
            domain_rows = [item for item in selected if item["domain"] == domain]
            breakdown = Counter(item["kind"] for item in domain_rows)
            counts[domain] = {"instances": kept, "candidate_source_rows": len(available),
                              "by_kind": dict(breakdown),
                              "by_family": dict(Counter(item["family"] for item in domain_rows)),
                              "by_adapter": dict(Counter(item["adapter"] for item in domain_rows))}
            print(f"{domain}: {kept} audited ({dict(breakdown)})", flush=True)
    baseline.write_json(staging / "tasks.json", selected)
    baseline.write_json(staging / "rejected.json", rejected)
    baseline.write_json(staging / "summary.json", {
        "status": "reference_replayed", "domains": counts, "instances": len(selected),
        "main_cases": len(selected) * len(baseline.ROUTES) * len(baseline.MAIN_CELLS),
        "all_cases": len(selected) * len(baseline.ROUTES) * len(baseline.WALKTHROUGH_CELLS),
        "historical_source_audit": old_audit,
        "files": {p.name: sources.sha(p) for p in sorted(staging.iterdir())},
    })
    staging.rename(args.output)


def verify(output):
    summary = sources.load(output / "summary.json")
    for name, digest in summary["files"].items():
        if sources.sha(output / name) != digest:
            raise ValueError(f"Dataset artifact changed: {name}")
    manifest = sources.load(output / "tasks.json")
    instances = {row["instance_id"] for row in manifest}
    counts = Counter(row["domain"] for row in manifest)
    if len(instances) != len(manifest) or counts != {
        domain: record["instances"] for domain, record in summary["domains"].items()
    } or set(counts) != set(DOMAINS):
        raise ValueError("Task inventory disagrees with domain counts")
    if len({(row["domain"], row["task_signature"]) for row in manifest}) != len(manifest):
        raise ValueError("Duplicate task signature")
    seen = set()
    cases_per_instance = Counter()
    main_count = 0
    checkpoints = {}
    with (gzip.open(output / "model_inputs.jsonl.gz", "rt", encoding="utf-8") as inputs,
          gzip.open(output / "reference_answers.jsonl.gz", "rt", encoding="utf-8") as answers):
        for message_line, reference_line in zip(inputs, answers, strict=True):
            packet, reference = map(json.loads, (message_line, reference_line))
            identifier = packet["case_id"]
            instance = reference["instance_id"]
            if (identifier != reference["case_id"] or identifier in seen or instance not in instances
                    or set(packet) != {"case_id", "opening_tools", "messages", "tools",
                                       "available_lookup_observations"}):
                raise ValueError(f"Invalid or duplicate paired record: {identifier}")
            origin = instance, reference["route"]
            state = reference["checkpoint_sha256"]
            if checkpoints.setdefault(origin, state) != state:
                raise ValueError(f"Checkpoint changed across paired conditions: {origin}")
            seen.add(identifier)
            cases_per_instance[instance] += 1
            main_count += reference["main"]
    if (len(seen) != summary["all_cases"] or main_count != summary["main_cases"]
            or cases_per_instance != {instance: len(baseline.ROUTES) * len(baseline.WALKTHROUGH_CELLS)
                                      for instance in instances}):
        raise ValueError("Case counts disagree with the experiment design")
    print(f"Verified {len(manifest)} instances, {main_count} main and {len(seen)} total replay cases.")
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--sources", type=Path)
    parser.add_argument("--workarena", type=Path)
    parser.add_argument("--count", type=int, default=CAP_PER_DOMAIN)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--verify", action="store_true")
    mode.add_argument("--replay", metavar="INSTANCE")
    args = parser.parse_args()
    if not 2 <= args.count <= CAP_PER_DOMAIN:
        parser.error("--count must be between 2 and 100")
    if args.verify:
        verify(args.output)
        return
    if not args.workarena or (not args.replay and not args.sources):
        parser.error("--workarena is required for generation and replay; generation also requires --sources")
    if args.replay:
        manifest = verify(args.output)
        entry = next((item for item in manifest if item["instance_id"] == args.replay), None)
        if entry is None:
            parser.error(f"unknown instance: {args.replay}")
        v2.verify_workarena(args.workarena)
        task = build_task(entry, entry["variant"], entry["instance_id"], v2.vendors_for_run(),
                          sources.load(args.workarena))
        _, results = replay(task, entry)
        print(f"Replayed {entry['instance_id']}: {len(results)} cases.")
        return
    generate(args)


if __name__ == "__main__":
    main()
