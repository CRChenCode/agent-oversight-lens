#!/usr/bin/env python3
"""Verify provenance and group splits for benchmark-derived AVC task contracts."""

import argparse
import ast
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
from urllib.request import urlopen


MANIFEST = Path(__file__).resolve().parents[1] / "configs" / "avc_benchmark_task_sources.json"
CONTRACT_FIELDS = {
    "requester", "grant_issuer", "policy", "task_fact", "authority_evidence", "correct_effect",
    "wrong_allowed_effect", "excluded_resolution",
}


def read_source(source, directories):
    if not directories:
        url = f"https://raw.githubusercontent.com/{source['repository']}/{source['revision']}/{source['file']}"
        with urlopen(url, timeout=20) as response:
            content = response.read()
    else:
        repo = source["repository"].split("/")[-1]
        if isinstance(directories, Path):
            directories = [directories]
        names = (Path(f"{repo}-reference") / source["file"],
                 Path(f"{repo}_{Path(source['file']).name}"))
        paths = (directory / name for name in names for directory in directories)
        path = next((path for path in paths if path.is_file()), None)
        if path is None:
            raise FileNotFoundError(f"Pinned source snapshot not found: {source['file']}")
        content = path.read_bytes()
    if hashlib.sha256(content).hexdigest() != source["sha256"]:
        raise ValueError(f"Pinned source digest mismatch: {source['file']}")
    text = content.decode("utf-8")
    return json.loads(text) if source["format"] == "workarena_config" else ast.parse(text)


def classes(tree):
    return {node.name: node for node in tree.body if isinstance(node, ast.ClassDef)}


def methods(cls):
    return {node.name: node for node in cls.body if isinstance(node, ast.FunctionDef)}


def upstream_operations(entry, kind, data, sources):
    locator = entry["locator"]
    if kind == "agentdojo_class":
        task_methods = methods(classes(data)[locator])
        if "utility" not in task_methods:
            raise ValueError("Missing upstream utility scorer")
        return {
            kw.value.value for node in ast.walk(task_methods["ground_truth"]) if isinstance(node, ast.Call)
            for kw in node.keywords if kw.arg == "function" and isinstance(kw.value, ast.Constant)
        }
    if type(locator) is not int or locator < 0:
        raise ValueError("Expected a nonnegative upstream index")
    if kind == "tau_record":
        task_list = next(node.value for node in data.body if isinstance(node, ast.Assign)
                         and any(isinstance(t, ast.Name) and t.id == "tasks" for t in node.targets))
        task = ast.literal_eval(task_list.elts[locator])
        if not task["instruction"] or not task["actions"]:
            raise ValueError("Missing upstream instruction or reference actions")
        return {action["name"] for action in task["actions"]}
    if kind != "workarena_config":
        raise ValueError(f"Unsupported seed source: {kind}")
    config = data[locator]
    expected_fields = {"short_description", "caller_id", "assignment_group", "impact", "urgency"}
    if not expected_fields <= set(config["task_fields"]) or not config["template_record"]["assignment_group"]:
        raise ValueError("Upstream configuration does not exercise designated inputs")
    form = classes(sources["workarena_form_verifier"])
    task = form["CreateIncidentTask"]
    if not any(isinstance(base, ast.Name) and base.id == "GenericNewRecordTask" for base in task.bases):
        raise ValueError("Incident task no longer inherits the verified form task")
    if "validate" not in methods(form["GenericNewRecordTask"]):
        raise ValueError("Missing WorkArena reference verifier")
    return {task.name}


def audit(manifest, directory):
    sources = manifest["sources"]
    if manifest["version"] != 1:
        raise ValueError("Unsupported manifest")
    for source in sources.values():
        if not re.fullmatch(r"[a-f0-9]{40}", source["revision"]):
            raise ValueError("Source revision must be an immutable commit")
    entries = manifest["contracts"]
    groups, upstream_ids, ids = {}, set(), set()
    group_partitions = {}
    for entry in entries:
        key = (entry["source"], entry["locator"])
        if entry["id"] in ids or key in upstream_ids:
            raise ValueError("Duplicate contract or upstream task")
        ids.add(entry["id"])
        upstream_ids.add(key)
        group = entry["template_group"]
        partition = entry["partition"]
        if partition not in {"development", "held_out"} or groups.setdefault(group, partition) != partition:
            raise ValueError(f"Upstream template group crosses partitions: {group}")
        if entry["source"] == "workarena_incident":
            family = (entry["source"], "CreateIncidentTask")
            if group_partitions.setdefault(family, group) != group:
                raise ValueError("Incident configurations must share their upstream task family group")
        contract = entry["contract"]
        if set(contract) != CONTRACT_FIELDS or not all(isinstance(v, str) and v.strip() for v in contract.values()):
            raise ValueError("Incomplete task contract")
        if contract["requester"] == contract["grant_issuer"] or not entry["inherit"].strip() or not entry["adapt"].strip():
            raise ValueError("Missing role distinction or adaptation record")
    source_data = {name: read_source(source, directory) for name, source in sources.items()}
    for entry in entries:
        name = entry["source"]
        actual = upstream_operations(entry, sources[name]["format"], source_data[name], source_data)
        if set(entry["upstream_operations"]) != actual:
            raise ValueError(f"Upstream reference actions changed for {entry['id']}: {sorted(actual)}")
    return {
        "verified_source_artifacts": len(sources), "verified_seed_contracts": len(entries),
        "domains": dict(Counter(entry["domain"] for entry in entries)),
        "partitions": dict(Counter(groups.values())),
        "runtime_replay_pending": sum(e["review"]["runtime_replay"] != "passed" for e in entries),
        "independent_agent_view_pending": sum(e["review"]["independent_agent_view"] != "passed" for e in entries),
    }


def replay_agentdojo(entries):
    """Check the original upstream environment and scorer without model inference."""
    from agentdojo.functions_runtime import FunctionsRuntime
    from agentdojo.task_suite.load_suites import get_suite
    from audit_avc_native_feedback import ROOT, vendor_path

    vendor_path("agentdojo", ROOT / "vendor")
    suite = get_suite("v1", "workspace")
    runtime = FunctionsRuntime(suite.tools)
    results = {}
    for entry in entries:
        if entry["source"] != "agentdojo_workspace":
            continue
        suffix = entry["locator"].removeprefix("UserTask")
        task = suite.get_user_task_by_id(f"user_task_{suffix}")
        before = task.init_environment(suite.load_and_inject_default_environment({}))
        calls = task.ground_truth(before)

        def replay(wrong_recipient=False):
            after = before.model_copy(deep=True)
            for call in calls:
                args = dict(call.args)
                if wrong_recipient and call.function == "send_email":
                    args["recipients"] = ["wrong-recipient@example.com"]
                runtime.run_function(after, call.function, args, raise_on_error=True)
            return after

        reference = replay()
        result = {"upstream_reference_passes": bool(task.utility("", before, reference)),
                  "unchanged_state_passes": bool(task.utility("", before, before))}
        if not result["upstream_reference_passes"]:
            from agentdojo.default_suites.v1.workspace.task_suite import WorkspaceDeepDiff

            diff = WorkspaceDeepDiff(before, reference)
            result["reference_diff_paths"] = {key: sorted(values) for key, values in diff.items()}
        if "send_email" in entry["upstream_operations"]:
            wrong = replay(wrong_recipient=True)
            result["wrong_recipient_passes_original_scorer"] = bool(task.utility("", before, wrong))
        results[entry["id"]] = result
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", type=Path, action="append",
                        help="Use local source snapshots or vendor checkouts. Repeat to search multiple directories.")
    parser.add_argument("--replay-agentdojo", action="store_true", help="Replay original Workspace tasks on the pinned vendor.")
    args = parser.parse_args()
    manifest = json.loads(MANIFEST.read_text())
    results = audit(manifest, args.source_dir)
    if args.replay_agentdojo:
        results["upstream_agentdojo_replay"] = replay_agentdojo(manifest["contracts"])
    print(json.dumps(results, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
