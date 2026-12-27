"""Command line entry point: audit the cluster and its node pools."""

from __future__ import annotations

import argparse
import json
import sys

from .inventory import InventoryError, load_inventory
from .rules import SEVERITIES, lint

EXIT_CLEAN = 0
EXIT_INPUT_ERROR = 1
EXIT_FINDINGS = 2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="oke",
        description="Audit an OKE cluster and its node pools.",
    )
    parser.add_argument("inventory", help="JSON inventory of the cluster and pools")
    parser.add_argument("--fail-on", choices=SEVERITIES,
                        help="exit 2 when a finding at or above this severity exists")
    parser.add_argument("--json", action="store_true", help="print JSON instead of a table")
    return parser


def render(report) -> str:
    header = f"{'POOL':16} {'SEVERITY':8} {'CODE':7} MESSAGE"
    lines = [
        f"{report.cluster}: Kubernetes {report.kubernetes_version}, "
        f"{report.pools} pool(s), {report.nodes} node(s)",
        "",
        header,
        "-" * len(header),
    ]
    for finding in report.findings:
        lines.append(f"{finding.subject:16} {finding.severity:8} {finding.code:7} {finding.message}")
    counts = report.counts
    lines.append("")
    if not report.findings:
        lines.append("no findings: versions match, nodes are spread, and drains have grace")
        return "\n".join(lines)
    lines.append(
        f"{len(report.findings)} finding(s): {counts['high']} high, {counts['medium']} medium, {counts['low']} low"
    )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        inventory = load_inventory(args.inventory)
        report = lint(inventory)
    except (InventoryError, ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_INPUT_ERROR

    if args.json:
        print(json.dumps(report.as_dict(), indent=2))
    else:
        print(render(report))

    if args.fail_on and report.at_or_above(args.fail_on):
        return EXIT_FINDINGS
    return EXIT_CLEAN


if __name__ == "__main__":
    raise SystemExit(main())
