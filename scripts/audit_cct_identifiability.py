#!/usr/bin/env python3
"""Print CCT's zero-inference Gate-A identifiability audit."""

from oversight_lens.cct_identifiability import audit_identifiability, render_identifiability_report


def main() -> None:
    print(render_identifiability_report(audit_identifiability()))


if __name__ == "__main__":
    main()
