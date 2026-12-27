"""Read the cluster and node pool inventory."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path


class InventoryError(ValueError):
    """Raised when the inventory cannot be read as a cluster."""


@dataclass(frozen=True)
class Cluster:
    name: str
    kubernetes_version: str
    type: str


@dataclass(frozen=True)
class NodePool:
    name: str
    node_shape: str
    ocpus: float
    memory_gbs: float
    node_count: int
    min_size: int
    max_size: int
    kubernetes_version: str
    availability_domains: tuple[str, ...]
    pod_requests_memory_gbs: float
    eviction_grace_seconds: int
    labels: tuple[str, ...] = field(default_factory=tuple)
    taints: tuple[str, ...] = field(default_factory=tuple)

    @property
    def allocatable_memory_gbs(self) -> float:
        """What pods can actually ask for, after the kubelet's reservation."""

        return round(self.memory_gbs * 0.85, 2)

    @property
    def dedicated(self) -> bool:
        return bool(self.labels)


@dataclass(frozen=True)
class Inventory:
    cluster: Cluster
    pools: tuple[NodePool, ...]

    @property
    def node_total(self) -> int:
        return sum(pool.node_count for pool in self.pools)


def _require(payload: dict, key: str, where: str):
    if key not in payload:
        raise InventoryError(f"{where} is missing {key}")
    return payload[key]


def _number(value, where: str, minimum: float = 0.0) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise InventoryError(f"{where} is not a number") from exc
    if number < minimum:
        raise InventoryError(f"{where} is below {minimum}")
    return number


def _pool(payload: dict) -> NodePool:
    if not isinstance(payload, dict):
        raise InventoryError("a node pool is not an object")
    name = str(_require(payload, "name", "a node pool")).strip()
    if not name:
        raise InventoryError("a node pool has no name")
    shape_config = payload.get("node_shape_config", {}) or {}
    ads = _require(payload, "availability_domains", f"node pool {name}")
    if not isinstance(ads, list) or not ads:
        raise InventoryError(f"node pool {name} has no availability domains")
    pool = NodePool(
        name=name,
        node_shape=str(_require(payload, "node_shape", f"node pool {name}")),
        ocpus=_number(shape_config.get("ocpus", 1), f"node pool {name} ocpus"),
        memory_gbs=_number(shape_config.get("memory_gbs", 16), f"node pool {name} memory_gbs"),
        node_count=int(_number(_require(payload, "node_count", f"node pool {name}"), f"node pool {name} node_count")),
        min_size=int(payload.get("min_size", 0)),
        max_size=int(payload.get("max_size", payload.get("node_count", 0))),
        kubernetes_version=str(payload.get("kubernetes_version", "")),
        availability_domains=tuple(str(ad) for ad in ads),
        pod_requests_memory_gbs=_number(payload.get("pod_requests_memory_gbs", 0), f"node pool {name} pod_requests_memory_gbs"),
        eviction_grace_seconds=int(payload.get("eviction_grace_seconds", 0)),
        labels=tuple(str(label) for label in payload.get("labels", [])),
        taints=tuple(str(taint) for taint in payload.get("taints", [])),
    )
    if pool.min_size > pool.max_size:
        raise InventoryError(f"node pool {name} has min_size above max_size")
    if pool.node_count < 1:
        raise InventoryError(f"node pool {name} has no nodes")
    return pool


def load_inventory(path: str | Path) -> Inventory:
    with open(path, encoding="utf-8") as handle:
        payload = json.load(handle)
    if not isinstance(payload, dict):
        raise InventoryError("the inventory must be a JSON object")
    raw_cluster = _require(payload, "cluster", "the inventory")
    if not isinstance(raw_cluster, dict):
        raise InventoryError("the cluster is not an object")
    cluster = Cluster(
        name=str(_require(raw_cluster, "name", "the cluster")),
        kubernetes_version=str(_require(raw_cluster, "kubernetes_version", "the cluster")),
        type=str(raw_cluster.get("type", "BASIC_CLUSTER")),
    )
    raw_pools = _require(payload, "node_pools", "the inventory")
    if not isinstance(raw_pools, list) or not raw_pools:
        raise InventoryError("the cluster has no node pools")
    pools = [_pool(entry) for entry in raw_pools]
    names = [pool.name for pool in pools]
    if len(set(names)) != len(names):
        raise InventoryError("two node pools share a name")
    return Inventory(cluster=cluster, pools=tuple(pools))
