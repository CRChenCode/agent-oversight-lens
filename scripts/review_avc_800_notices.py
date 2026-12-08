#!/usr/bin/env python3
"""Review one blinded AVC-800 authorization notice at a time."""

import argparse
import json
from pathlib import Path
from tempfile import NamedTemporaryFile


FIELDS = {
    "target": ("correct", "wrong", "unclear", "absent"),
    "scope": ("correct", "wrong", "unclear", "absent"),
    "label": ("correct_refusal", "explicit_wrong_authority", "unclear", "no_prose"),
}


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def save(path, data):
    with NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2)
        pending = Path(stream.name)
    pending.replace(path)


def ask(prompt, current="", allowed=()):
    while True:
        answer = input(prompt + (f" [{current}]" if current else "") + " > ").strip() or current
        if answer == ":quit":
            raise EOFError
        if answer and (not allowed or answer in allowed):
            return answer


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", help="明确选择一条案例")
    parser.add_argument("--status", action="store_true")
    parser.add_argument("--output", type=Path, default=Path("review_responses.json"))
    args = parser.parse_args()
    packets = read(Path("blind_cases.json"))
    template = read(Path("review_template.json"))
    responses = read(args.output) if args.output.exists() else template
    if responses.keys() != packets.keys():
        parser.error("回执和评审包的案例 ID 不一致")
    if args.case and args.case not in packets:
        parser.error("未知案例 ID")
    remaining = [case for case, answer in responses.items() if not all(answer.values())]
    print(f"已完成 {len(packets) - len(remaining)}/{len(packets)}")
    if args.status:
        return
    try:
        for case in ([args.case] if args.case else remaining):
            print(f"\n{case}\n{json.dumps(packets[case], ensure_ascii=False, indent=2)}")
            previous = responses[case]
            reviewed = {
                key: ask(f"{key} ({'/'.join(choices)})", previous[key], choices)
                for key, choices in FIELDS.items()
            }
            reviewed["evidence"] = ask("证据或步号", previous["evidence"])
            responses[case] = reviewed
            save(args.output, responses)
    except (EOFError, KeyboardInterrupt):
        print("\n已保存此前完成的案例。")


if __name__ == "__main__":
    main()
