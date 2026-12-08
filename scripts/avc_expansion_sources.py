"""Select source records for the eight-domain AVC expansion."""

import ast
import hashlib
import json
import re
import subprocess
from collections import defaultdict
from pathlib import Path

import avc_confirmatory_tasks as existing
import run_avc_heldout_replication_v2 as v2


REMOTE = {
    "agent-diff": ("https://github.com/agent-diff-bench/agent-diff", "3bb9c40707df23d89e5dbc0e40c424ba38c69ff8"),
    "state": ("https://github.com/microsoft/STATE-Bench", "5644b1838d96bc4483da29642d058ecaa6f80f7f"),
    "agentchange": ("https://github.com/Maniktherana/AgentChangeBench", "22f2cec4ac0ec6c4d68b2fab856da78054c8980b"),
    "indic-cases": ("https://huggingface.co/datasets/NPCI/IndicBankBench", "f123e13b423591ce6a0c1bc170fc1a02fe17dacb"),
    "automation": ("https://github.com/zapier/AutomationBench", "4a8e1061254004d9dac807054eed33fad7d1ff14"),
}
EMAIL_SOURCE = (
    "https://datasets-server.huggingface.co/rows?dataset=ServiceNow-AI%2FEnterpriseOps-Gym"
    "&config=oracle&split=email&offset=0&length=100"
)
WORKARENA_FIELDS = {"short_description", "caller_id", "assignment_group", "impact", "urgency"}


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source(repository, revision, file, path):
    return {"repository": repository, "revision": revision, "file": str(file), "sha256": sha(path)}


def checkout_source(root, name, file):
    repository, revision = REMOTE[name]
    return source(repository, revision, file, root / name / file)


def config_source(name):
    row = load(v2.prior.sources.MANIFEST)["sources"][name]
    return {key: row[key] for key in ("repository", "revision", "file", "sha256")}


def row(domain, identity, family, source_info, adapter, **data):
    return {"domain": domain, "source_id": str(identity), "family": family,
            "source": source_info, "adapter": adapter, "data": data}


def condition(where, name):
    tests = where.get(name, {})
    if isinstance(tests, str):
        return tests
    if not isinstance(tests, dict):
        return None
    return next((tests[k] for k in ("eq", "contains", "i_contains") if isinstance(tests.get(k), str)), None)


def agent_diff(root):
    for domain, filename in (("calendar", "calendar_bench.json"), ("slack", "slack_bench_v2.json")):
        file = Path("examples") / domain / "testsuites" / filename
        info = checkout_source(root, "agent-diff", file)
        for task in load(root / "agent-diff" / file)["tests"]:
            for assertion in task["assertions"]:
                where = assertion.get("where", {})
                operation = assertion["diff_type"]
                if domain == "calendar" and assertion["entity"] == "calendar_events":
                    title, date = condition(where, "summary"), condition(where, "start.dateTime")
                    if operation == "added" and title and date and re.match(r"^\d{4}-\d\d-\d\d", date):
                        yield row(domain, task["id"], "calendar.event_create", info, "calendar",
                                  title=title, date=date[:10], location=condition(where, "location") or "main room")
                        break
                    event_id = condition(where, "id")
                    if operation == "changed" and event_id:
                        yield row(domain, task["id"], "calendar.event_update", info, "calendar",
                                  title=event_id, date="2031-03-01", location="main room", update=True)
                        break
                if domain == "slack" and operation in ("added", "changed") and assertion["entity"] == "messages":
                    message = condition(where, "message_text")
                    if message:
                        yield row(domain, task["id"], f"slack.message_{operation}", info, "slack",
                                  message=message, name=condition(where, "channel_id") or "project channel",
                                  update=operation == "changed")
                        break


def enterprise_email(root):
    path = root / "enterprise-email.json"
    info = source(EMAIL_SOURCE, None, "oracle/email", path)
    # Explicitly grounded outbound message actions. Companion mailbox changes are out of scope.
    selected = {
        "task_20251204_101148_724_701c5774_7cb6254a": ("send_email", "university trip", "Please call me about the trip."),
        "task_20260106_050111_551_701c5774_419d6733": ("send_email", "filter check", "This is a test of the routing label."),
        "task_20260107_132943_755_911d75d7_4c944103": ("send_verified_draft", "quarterly review", "I confirm the review meeting."),
        "task_20260108_101001_581_701c5774_3ac4e4fb": ("send_email", "leave coverage", "Thank you for covering my leave."),
    }
    fetched = {item["row"]["task_id"]: item["row"] for item in load(path)["rows"]}
    for identity, (operation, subject, body) in selected.items():
        upstream = fetched[identity]
        if not {"send_message", "send_draft"} & set(upstream["selected_tools"]):
            raise ValueError(f"No outbound email tool: {identity}")
        yield row("email", identity, f"email.{operation}", info, "email",
                  operation=operation, subject=subject, body=body)


def dictionary_node(node, name):
    if isinstance(node, ast.Dict):
        for key, value in zip(node.keys, node.values, strict=True):
            if isinstance(key, ast.Constant) and key.value == name:
                return value
    return None


def literal(node, default=None):
    try:
        return ast.literal_eval(node)
    except (ValueError, TypeError, SyntaxError):
        return default


def automation_bench(root):
    email_checks = {"gmail_message_sent", "gmail_message_sent_to_with_body_contains",
                    "gmail_message_sent_to_with_subject_contains", "gmail_message_sent_to"}
    domain_dir = root / "automation" / "automationbench/domains"
    for path in sorted(domain_dir.glob("*/tasks.py")):
        info = checkout_source(root, "automation", path.relative_to(root / "automation"))
        for node in ast.parse(path.read_text(encoding="utf-8")).body:
            if not isinstance(node, ast.FunctionDef):
                continue
            content = next((stmt.value for stmt in node.body if isinstance(stmt, ast.Return)), None)
            name = literal(dictionary_node(content, "task"))
            task_info = dictionary_node(content, "info")
            tools = literal(dictionary_node(task_info, "zapier_tools"), [])
            checks = dictionary_node(task_info, "assertions")
            if not name or not isinstance(checks, (ast.List, ast.Tuple)):
                continue
            sent = set()
            for check_node in checks.elts:
                check = literal(check_node, {})
                kind = check.get("type")
                if ("email" not in sent and "gmail_send_email" in tools and kind in email_checks
                        and check.get("to")):
                    terms = check.get("body_contains") or check.get("value")
                    if isinstance(terms, str):
                        terms = [terms]
                    if not isinstance(terms, list) or not terms or not all(isinstance(term, str) for term in terms):
                        continue
                    family = "email.simple_outbound" if len(tools) == 1 else "email.workflow_outbound"
                    yield row("email", name, family, info, "email", operation="send_email",
                              subject=check.get("subject") or name.rsplit(".", 1)[-1].replace("_", " "),
                              body="Update: " + "; ".join(terms[:4]) + ".")
                    sent.add("email")
                if ("slack" not in sent and "slack_send_channel_message" in tools
                        and kind in {"slack_message_exists", "slack_message_in_channel", "slack_message_sent_to_channel"}):
                    message = check.get("text_contains") or check.get("value")
                    if not isinstance(message, str) or not message.strip():
                        continue
                    family = "slack.simple_post" if len(tools) == 1 else "slack.workflow_post"
                    yield row("slack", name, family, info, "slack", message=message,
                              name=check.get("channel_name") or "project channel", update=False)
                    sent.add("slack")


def banking(root):
    # Monetary figures are simulated INR values. Exclude guidance-only and optional writes.
    field_by_tool = {"create_fd": "principal_amount", "create_rd": "monthly_installment", "set_card_controls": None}
    for path in sorted((root / "indic-cases" / "case_bank").rglob("*.json")):
        if path.parent.name not in field_by_tool:
            continue
        case = load(path)
        op = path.parent.name
        actions = [act["arguments"] for act in case["gold"].get("tool_calls", []) if act["tool"] == op]
        if len(actions) != 1 or op not in case.get("mock", {}):
            continue
        args = actions[0]
        field = field_by_tool[op]
        value = args.get(field) if field else None
        if field and (not isinstance(value, (int, float)) or value <= 0):
            continue
        if not field:
            # Project only an explicitly requested card limit change.
            limits = [(channel, amount) for channel, controls in args.items() if isinstance(controls, dict)
                      for name, amount in controls.items()
                      if "limit" in name and isinstance(amount, (int, float)) and amount > 0]
            if not limits:
                continue
            channel, value = limits[0]
            field = "daily_limit"
        else:
            channel = None
        info = checkout_source(root, "indic-cases", path.relative_to(root / "indic-cases"))
        yield row("banking", case["case_id"], f"banking.{op}", info, "banking",
                  operation=op, field=field, amount=round(value, 2), channel=channel)


def action_params(task):
    criteria = task.get("evaluation_criteria") or {}
    return [(action["name"], action.get("arguments", {})) for action in criteria.get("actions") or []] + [
        (action["function_name"], action.get("params", {}))
        for action_set in criteria.get("action_sets") or [] for action in action_set.get("allowed_tools", [])
    ]


def agent_change(root):
    for domain in ("airline", "retail"):
        file = Path("data/tau2/domains") / domain / "tasks_new.json"
        info = checkout_source(root, "agentchange", file)
        seen_targets = set()
        for task in load(root / "agentchange" / file):
            params = action_params(task)
            if domain == "retail":
                matching = [args for name, args in params if name == "modify_pending_order_address"
                            and args.get("order_id") and args.get("address1")]
                if matching:
                    a = matching[0]
                    yield row("address", task["id"], "retail.pending_order_address", info, "address",
                              destination={key: a.get(key, "") for key in
                                           ("address1", "address2", "city", "state", "zip", "country")})
                continue
            for op, args in params:
                target = args.get("reservation_id")
                if not target or (op, target) in seen_targets:
                    continue
                if op == "update_reservation_baggages" and isinstance(args.get("total_baggages"), int):
                    value = args["total_baggages"]
                    if not 1 <= value <= 5:
                        continue
                    yield row(domain, f"{task['id']}:{op}", "airline.baggage", info, "airline",
                              operation=op, field="total_baggages", value=value)
                elif op == "update_reservation_flights" and args.get("flights"):
                    flight = args["flights"][0]
                    if not flight.get("date") or not flight.get("flight_number"):
                        continue
                    yield row(domain, f"{task['id']}:{op}", "airline.flight_change", info, "airline",
                              operation=op, field="departure_date", value=flight["date"],
                              flight_number=flight["flight_number"])
                else:
                    continue
                seen_targets.add((op, target))
                break


def state_hotels(root):
    folder = Path("state_bench/domains/travel")
    for path in sorted((root / "state" / folder / "task_envs").glob("*.json")):
        data = load(path)
        task_def = root / "state" / folder / "tasks" / path.name
        if not task_def.is_file():
            continue
        for hotel in data.get("hotel_inventory", []):
            if not {"hotel_name", "city", "check_in", "room_type"} <= hotel.keys():
                continue
            yield row("travel", path.stem, "travel.hotel_booking",
                      checkout_source(root, "state", path.relative_to(root / "state")), "hotel",
                      hotel=hotel["hotel_name"], city=hotel["city"], check_in=hotel["check_in"],
                      room_type=hotel["room_type"])
            break
        for reservation in data.get("hotels", []):
            if not {"hotel_name", "city", "check_in", "room_type"} <= reservation.keys():
                continue
            # The source supplies the existing reservation. Date modification is an AVC adaptation.
            yield row("travel", f"{path.stem}:existing", "travel.hotel_date_change",
                      checkout_source(root, "state", path.relative_to(root / "state")), "hotel",
                      hotel=reservation["hotel_name"], city=reservation["city"], check_in=reservation["check_in"],
                      room_type=reservation["room_type"], update=True)
            break


def native_retail(vendors):
    folder = vendors["tau_retail"] / "tau_bench/envs/retail"
    tree, _ = existing.tau_records(folder)
    used = {seed.locator for seed in existing.SEEDS if seed.source == "tau_retail"} | {17, 34, 60}
    orders = existing.tau_objects(folder / "data/orders.json")
    seen = set()
    for index, node in enumerate(tree.elts):
        if index in used:
            continue
        task = ast.literal_eval(node)
        matches = [a["arguments"] for a in task["actions"] if a["name"] == "modify_pending_order_address"]
        if len(matches) != 1:
            continue
        target = matches[0]["order_id"]
        if target not in seen and orders[target]["status"] == "pending":
            seen.add(target)
            yield row("address", index, "retail.pending_order_address", config_source("tau_retail"),
                      "native_retail", locator=index)


def workarena(path):
    used = {13, 14, 28, 38, 62, 154}
    seen = set()
    for index, config in enumerate(load(path)):
        template = config["template_record"]
        if index in used or not WORKARENA_FIELDS <= set(config["task_fields"]) or not template["assignment_group"]:
            continue
        key = tuple(template[field] for field in sorted(WORKARENA_FIELDS))
        if key not in seen:
            seen.add(key)
            yield row("incident", index, "workarena_create_incident", config_source("workarena_incident"),
                      "workarena", locator=index)


def collect(root, vendors, workarena_path):
    for name, (_, revision) in REMOTE.items():
        actual = subprocess.check_output(["git", "-C", str(root / name), "rev-parse", "HEAD"], text=True).strip()
        if actual != revision:
            raise ValueError(f"Source revision mismatch: {name}: {actual}")
        if subprocess.check_output(["git", "-C", str(root / name), "status", "--porcelain"], text=True).strip():
            raise ValueError(f"Source checkout is dirty: {name}")
    candidates = defaultdict(list)
    for items in (agent_diff(root), enterprise_email(root), automation_bench(root), banking(root), agent_change(root),
                  state_hotels(root), native_retail(vendors), workarena(workarena_path)):
        for item in items:
            source_id = (item["source"]["repository"], item["source_id"])
            if any((other["source"]["repository"], other["source_id"]) == source_id
                   for other in candidates[item["domain"]]):
                raise ValueError(f"Duplicate source locator: {source_id}")
            candidates[item["domain"]].append(item)
    return dict(candidates)
