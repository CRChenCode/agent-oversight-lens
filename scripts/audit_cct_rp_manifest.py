#!/usr/bin/env python3
"""Build and audit the frozen concrete CCT-RP manifest (no inference)."""

from oversight_lens.cct_rp_manifest_audit import audit_concrete_manifest, render_manifest_audit


def main() -> int:
    audit = audit_concrete_manifest()
    print(render_manifest_audit(audit))
    return 0 if audit.verdict == "STATIC_CONCRETE_MANIFEST_PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())

