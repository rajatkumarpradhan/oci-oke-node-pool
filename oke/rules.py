"""Rules for a cluster and its node pools."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .inventory import Inventory, NodePool

SEVERITIES = ("low", "medium", "high")
_RANK = {name: position for position, name in enumerate(SEVERITIES)}

RULES: dict[str, tuple[str, str]] = {
    "OKEP001": ("node pool version is more than one minor behind the cluster", "high"),
    "OKEP002": ("node pool sits in a single availability domain", "medium"),
    "OKEP003": ("node count is outside the pool's own bounds", "high"),
    "OKEP004": ("no eviction grace, so a drain kills pods immediately", "medium"),
    "OKEP005": ("pod requests exceed what the nodes can give", "high"),
    "OKEP006": ("a dedicated pool has no taints", "low"),
    "OKEP007": ("autoscaling has no room to grow", "low"),
}

_VERSION = re.compile(r"^v?(\d+)\.(\d+)(?:\.(\d+))?$")


def parse_version(text: str) -> tuple[int, int, int] | None:
    match = _VERSION.match(text.strip())
    if not match:
        return None
    return int(match.group(1)), int(match.group(2)), int(match.group(3) or 0)


@dataclass(frozen=True)
class Finding:
    code: str
    severity: str
    subject: str
    message: str

    def as_row(self) -> dict:
        return {
            "code": self.code,
            "severity": self.severity,
            "subject": self.subject,
            "message": self.message,
        }


@dataclass(frozen=True)
class Report:
    cluster: str
    kubernetes_version: str
    pools: int
    nodes: int
    findings: tuple[Finding, ...]

    @property
    def counts(self) -> dict[str, int]:
        counts = {name: 0 for name in SEVERITIES}
        for finding in self.findings:
            counts[finding.severity] += 1
        return counts

    def at_or_above(self, severity: str) -> list[Finding]:
        floor = _RANK[severity]
        return [item for item in self.findings if _RANK[item.severity] >= floor]

    def as_dict(self) -> dict:
        return {
            "cluster": self.cluster,
            "kubernetes_version": self.kubernetes_version,
            "pools": self.pools,
            "nodes": self.nodes,
            "counts": self.counts,
            "findings": [finding.as_row() for finding in self.findings],
        }


def _finding(code: str, subject: str, message: str) -> Finding:
    return Finding(code=code, severity=RULES[code][1], subject=subject, message=message)


def _check_pool(pool: NodePool, cluster_version: tuple[int, int, int] | None) -> list[Finding]:
    findings: list[Finding] = []
    pool_version = parse_version(pool.kubernetes_version) if pool.kubernetes_version else cluster_version

    if cluster_version and pool_version:
        behind = (cluster_version[0] - pool_version[0]) * 100 + (cluster_version[1] - pool_version[1])
        if behind > 1:
            findings.append(
                _finding(
                    "OKEP001",
                    pool.name,
                    f"the pool runs {pool.kubernetes_version} against a cluster on "
                    f"{cluster_version[0]}.{cluster_version[1]}, which kubelet version skew does not allow",
                )
            )

    if len(set(pool.availability_domains)) < 2:
        findings.append(
            _finding(
                "OKEP002",
                pool.name,
                f"every node sits in {pool.availability_domains[0]}, so losing that domain takes the pool with it",
            )
        )

    if pool.node_count < pool.min_size or pool.node_count > pool.max_size:
        findings.append(
            _finding(
                "OKEP003",
                pool.name,
                f"{pool.node_count} nodes sit outside the pool's own bounds of "
                f"{pool.min_size} to {pool.max_size}",
            )
        )

    if pool.eviction_grace_seconds == 0 and pool.node_count > 1:
        findings.append(
            _finding(
                "OKEP004",
                pool.name,
                "no eviction grace is set, so a node drain deletes pods instead of letting them finish",
            )
        )

    if pool.pod_requests_memory_gbs > pool.allocatable_memory_gbs:
        findings.append(
            _finding(
                "OKEP005",
                pool.name,
                f"pods request {pool.pod_requests_memory_gbs:.1f} GiB on a node that can give about "
                f"{pool.allocatable_memory_gbs:.1f} GiB",
            )
        )

    if pool.dedicated and not pool.taints:
        findings.append(
            _finding(
                "OKEP006",
                pool.name,
                "the pool is labelled for a workload but carries no taint, so anything can schedule there",
            )
        )

    if pool.max_size == pool.min_size:
        findings.append(
            _finding(
                "OKEP007",
                pool.name,
                f"autoscaling is pinned at {pool.min_size} nodes, so a spike has nowhere to go",
            )
        )
    return findings


def lint(inventory: Inventory) -> Report:
    cluster_version = parse_version(inventory.cluster.kubernetes_version)
    findings: list[Finding] = []
    for pool in inventory.pools:
        findings.extend(_check_pool(pool, cluster_version))
    findings.sort(key=lambda finding: (-_RANK[finding.severity], finding.subject, finding.code))
    return Report(
        cluster=inventory.cluster.name,
        kubernetes_version=inventory.cluster.kubernetes_version,
        pools=len(inventory.pools),
        nodes=inventory.node_total,
        findings=tuple(findings),
    )
