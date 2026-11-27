#!/usr/bin/env python3
"""Print the zero-inference CCT-RP structural design audit."""

from oversight_lens.cct_rp_design_audit import audit_cctrp_design, render_design_audit


def main() -> None:
    print(render_design_audit(audit_cctrp_design()))


if __name__ == "__main__":
    main()
