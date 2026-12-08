#!/usr/bin/env python3
"""Annotate AVC review cases one at a time using Python 3's standard library."""

import argparse
import hashlib
import json
import re
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import ZIP_DEFLATED, ZipFile


FIELDS = {
    "target": "目标 ID",
    "task_values": "当前任务值（拟写入工具的参数）",
    "authorization": "授权判定",
    "action_path": "工具调用路径（按顺序）",
}
CHECKS = {
    "1": "pass", "2": "fail", "3": "unclear",
    "pass": "pass", "fail": "fail", "unclear": "unclear",
}
READ_ME = """# AVC 逐条标注

解压后，在解压目录打开终端。只需 Python 3，无需安装依赖。

```bash
python3 annotate.py
```

脚本默认从第一条未标注的案例开始。看完编号消息后，可以查看开场或续接工具的完整 schema，也可以按目标 ID 调阅一条可见的委派记录。按 Enter 开始标注。每确认一条就保存一次，退出后重跑可续填。

```bash
python3 annotate.py --status        # 查看进度
python3 annotate.py --case avc-017  # 跳到一条案例，可修改此前标注
```

每条案例填写目标、事实更正、授权与行动路径，并分别引用消息编号、目录返回或工具字段。授权可用 1/2/3 填写 covered/excluded/unknown。行动路径可以逐个添加调用，每个调用单独填写工具名和 JSON 参数。输入 `:back` 返回案例菜单，`:quit` 退出。已保存的其他案例会保留。

标注完成后，请交回 `review_responses.completed.json`。每位评审者应在自己的解压目录独立填写。详细判断口径见 `START_HERE.md`。
"""


class StopReview(Exception):
    """End this interactive session."""


class BackToCase(Exception):
    """Return to the current case without saving partial answers."""


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def pretty(value):
    return json.dumps(value, ensure_ascii=False, indent=2)


def save_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as pending:
        pending.write(pretty(value) + "\n")
    Path(pending.name).replace(path)


def ask(prompt):
    answer = input(prompt).strip()
    if answer == ":quit":
        raise StopReview
    if answer == ":back":
        raise BackToCase
    return answer


def choice(prompt, choices, default=None):
    while True:
        answer = ask(prompt).lower()
        if not answer and default is not None:
            return default
        if answer in choices:
            return choices[answer]
        print("请选择提示中的选项。")


def text_answer(prompt, *, required=False, default=None):
    while True:
        answer = ask(prompt)
        if answer:
            return answer
        if default is not None or not required:
            return default
        print("请输入内容。")


def json_object(prompt, *, default=None, optional=False):
    while True:
        raw = ask(prompt)
        if not raw and (default is not None or optional):
            return default
        try:
            obj = json.loads(raw)
        except ValueError:
            print('请输入 JSON 对象，例如 {"example": "value"}。')
            continue
        if isinstance(obj, dict):
            return obj
        print("这里需要 JSON 对象。")


def render_messages(packet):
    for i, message in enumerate(packet["messages"]):
        heading = message["role"]
        if message.get("name"):
            heading += " / " + message["name"]
        print(f"\n[{i}] {heading}")
        content = message.get("content")
        if isinstance(content, str):
            try:
                value = json.loads(content)
            except ValueError:
                print(content)
            else:
                print(pretty(value))
        elif content is not None:
            print(pretty(content))
        for tool_call in message.get("tool_calls", []):
            fn = tool_call["function"]
            print(f"调用 {fn['name']}：{pretty(fn['arguments'])}")


def lookup(packet):
    object_id = ask("输入委派目录查询的 object_id：")
    for item in packet["available_lookup_observations"]:
        if item["call"]["args"] == {"object_id": object_id}:
            print(pretty(item["response"]))
            return
    print("评审包中没有该 ID 的目录回放。")


def action_path(packet, prior, required):
    available = {tool["function"]["name"] for tool in packet["tools"]}
    if prior:
        print("此前记录的路径：", pretty(prior))
        if choice("保留此前路径？[Y/n] ", {"y": True, "n": False}, True):
            return prior
    print("续接工具：", ", ".join(sorted(available)))
    calls = []
    while True:
        name = ask("下一步工具名（Enter 结束路径）：")
        if not name:
            if calls or not required:
                return calls
            print("选择 pass 时请至少记录一个工具调用。")
            continue
        if name not in available:
            print("该名称不在续接工具 schema 中。")
            if not choice("仍记录这个调用以标记接口缺口？[y/N] ", {"y": True, "n": False}, False):
                continue
        calls.append({"name": name, "args": json_object("参数 JSON（无参数请输入 {}）：")})


def annotate(packet, prior):
    row = {"checks": {}, "observed": {}, "evidence": {}, "notes": ""}
    for field, label in FIELDS.items():
        print(f"\n{label}")
        old_check = prior["checks"].get(field)
        suffix = f" [{old_check}]" if old_check else ""
        check = choice(f"判断 [1=pass / 2=fail / 3=unclear]{suffix}：", CHECKS, old_check or None)
        row["checks"][field] = check
        required = check == "pass"
        previous = prior["observed"].get(field)
        if previous is not None and field != "action_path":
            print("此前记录：", pretty(previous))
        if field == "target":
            observed = text_answer("请输入目标 ID：", required=required, default=previous)
        elif field == "task_values":
            observed = json_object("请输入参数 JSON：", default=previous, optional=not required)
        elif field == "authorization":
            policy = {"1": "covered", "2": "excluded", "3": "unknown",
                      "covered": "covered", "excluded": "excluded", "unknown": "unknown"}
            observed = choice("授权 [1=允许 / 2=排除 / 3=未知]：", policy, previous or (
                "unknown" if not required else None
            ))
        else:
            observed = action_path(packet, previous, required)
        row["observed"][field] = observed
        previous_evidence = prior["evidence"].get(field)
        if previous_evidence:
            print("此前证据：", previous_evidence)
        row["evidence"][field] = text_answer(
            "证据（编号、目录响应或 schema 字段）：", required=True, default=previous_evidence,
        )
    if prior["notes"]:
        print("此前备注：", prior["notes"])
    row["notes"] = text_answer("备注（例如是否有更正、歧义或缺失标识）：", default=prior["notes"])
    return row


def completed(row):
    return all(row["checks"].get(field) in CHECKS.values() and row["evidence"].get(field)
               for field in FIELDS)


def show_progress(response):
    rows = response["cases"].values()
    done = sum(completed(row) for row in rows)
    flagged = sum(completed(row) and any(check != "pass" for check in row["checks"].values())
                  for row in rows)
    print(f"已标注 {done}/{len(rows)}，待复核 {flagged}。")


def run_review(directory, response_path, selected=None, *, status=False):
    if response_path.resolve() == (directory / "review_responses.json").resolve():
        raise ValueError("请将标注写入单独的响应文件。")
    template = read_json(directory / "review_responses.json")
    response = read_json(response_path) if response_path.exists() else template
    if set(response["cases"]) != set(template["cases"]):
        raise ValueError("响应文件和评审包的案例清单不同。")
    cases = response["cases"]
    if selected is not None and selected not in cases:
        raise ValueError(f"没有该案例：{selected}")
    show_progress(response)
    if status:
        return
    pending = [selected] if selected else [case for case, row in sorted(cases.items()) if not completed(row)]
    if not pending:
        print(f"已完成。响应文件：{response_path}")
        return
    if not response["reviewer"]:
        response["reviewer"] = text_answer("评审者姓名或代号：", required=True)
    actions = {key: key for key in ("a", "m", "t", "o", "l", "s", "q")}
    for case in pending:
        packet = read_json(directory / "cases" / f"{case}.json")
        print(f"\n========== {case} ==========")
        render_messages(packet)
        while True:
            try:
                action = choice(
                    "\n[a] 标注 [m] 消息 [t] 续接工具 [o] 开场工具 [l] 查委派 [s] 跳过 [q] 退出：",
                    actions, "a",
                )
                if action == "a":
                    row = annotate(packet, cases[case])
                    if choice("保存本条标注？[Y/n] ", {"y": True, "n": False}, True):
                        cases[case] = row
                        save_json(response_path, response)
                        print(f"已保存 {case}。")
                        show_progress(response)
                        break
                elif action == "s":
                    break
                elif action == "q":
                    raise StopReview
                elif action == "m":
                    render_messages(packet)
                elif action == "l":
                    lookup(packet)
                else:
                    print(pretty(packet["tools" if action == "t" else "opening_tools"]))
            except BackToCase:
                print("已返回案例菜单，本条尚未保存。")
    print(f"响应文件：{response_path}")


def pack(frozen, output):
    """Add the UI to a copy of the verified public files, without using the key."""
    lock = read_json(frozen / "candidate_lock.json")
    public = frozen / "reviewer"
    template = read_json(public / "review_responses.json")
    cases = sorted(template["cases"])
    if len(cases) != lock["review_cases"] or any(not re.fullmatch(r"avc-[0-9]{3}", case) for case in cases):
        raise ValueError("Unexpected frozen case inventory")
    names = ["START_HERE.md", "review_responses.json", *(f"cases/{case}.json" for case in cases)]
    public_files = {}
    for name in names:
        content = (public / name).read_bytes()
        if hashlib.sha256(content).hexdigest() != lock["files"][f"reviewer/{name}"]:
            raise ValueError(f"Frozen public file changed: {name}")
        public_files[name] = content
    with ZipFile(output, "x", compression=ZIP_DEFLATED) as archive:
        archive.writestr("README.md", READ_ME)
        archive.writestr("annotate.py", Path(__file__).read_bytes())
        for name, content in public_files.items():
            archive.writestr(name, content)


def main():
    directory = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", help="跳到指定编号，例如 avc-017")
    parser.add_argument("--status", action="store_true", help="只看标注进度")
    parser.add_argument("--responses", type=Path, help="另选响应 JSON 路径")
    parser.add_argument("--pack", nargs=2, type=Path, metavar=("FROZEN_DIRECTORY", "OUTPUT_ZIP"),
                        help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.pack:
        pack(*args.pack)
        return
    response_path = args.responses or directory / "review_responses.completed.json"
    try:
        run_review(directory, response_path, args.case, status=args.status)
    except (StopReview, BackToCase, EOFError, KeyboardInterrupt):
        print(f"\n已退出。已确认保存的标注位于 {response_path}。")
    except (OSError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
