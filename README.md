# oci-oke-node-pool

Audits an OKE cluster and its node pools for the settings that fail during a drain, an upgrade or a lost domain.

A node pool can be healthy today and still be one node eviction away from an outage: no eviction grace, every node in one availability domain, a version two minors behind the control plane, pods requesting more memory than a node can give. This tool reads an inventory of the cluster and its pools, reports those, and names the pool and the reason. It does not call the OKE API.

## What it reports

```
$ python -m oke.cli samples/cluster.json --fail-on high
prod-oke: Kubernetes v1.30.2, 2 pool(s), 9 node(s)

POOL             SEVERITY CODE    MESSAGE
-----------------------------------------
batch            high     OKEP001 the pool runs v1.28.4 against a cluster on 1.30, which kubelet version skew does not allow
batch            high     OKEP003 3 nodes sit outside the pool's own bounds of 2 to 2
batch            high     OKEP005 pods request 62.0 GiB on a node that can give about 54.4 GiB
batch            medium   OKEP002 every node sits in AD-1, so losing that domain takes the pool with it
batch            medium   OKEP004 no eviction grace is set, so a node drain deletes pods instead of letting them finish
batch            low      OKEP006 the pool is labelled for a workload but carries no taint, so anything can schedule there
batch            low      OKEP007 autoscaling is pinned at 2 nodes, so a spike has nowhere to go

7 finding(s): 3 high, 2 medium, 2 low
```

Exit codes: `0` nothing at or above `--fail-on`, `2` something is, `1` the inventory could not be read.

## Rules

| Code | Severity | What it catches |
| --- | --- | --- |
| OKEP001 | high | A pool more than one minor version behind its cluster, which kubelet skew does not allow |
| OKEP002 | medium | Every node in one availability domain |
| OKEP003 | high | Node count outside the pool's own min and max |
| OKEP004 | medium | No eviction grace, so a drain deletes pods instead of letting them finish |
| OKEP005 | high | Pod memory requests above what the nodes can allocate |
| OKEP006 | low | A pool labelled for a workload but carrying no taint |
| OKEP007 | low | Autoscaling pinned at one size |

Allocatable memory is taken as 85% of the node's memory, which is roughly what the kubelet leaves after its own reservation and the OS.

## The inventory

```json
{
  "cluster": {"name": "prod-oke", "kubernetes_version": "v1.30.2", "type": "ENHANCED_CLUSTER"},
  "node_pools": [
    {"name": "web", "node_shape": "VM.Standard.E5.Flex",
     "node_shape_config": {"ocpus": 4, "memory_gbs": 32},
     "node_count": 6, "min_size": 3, "max_size": 12,
     "kubernetes_version": "v1.30.2",
     "availability_domains": ["AD-1", "AD-2"],
     "pod_requests_memory_gbs": 21.0,
     "eviction_grace_seconds": 3600,
     "labels": ["app=web"], "taints": ["dedicated=web:NoSchedule"]}
  ]
}
```

The reader refuses a pool with no availability domains, a pool with no nodes, a min above its max, a duplicate pool name, a negative memory, or a cluster with no pools.

## Terraform

`terraform/` builds the shape the audit expects: an enhanced cluster and a node pool with two placement configs, one per availability domain, a flexible node shape, an eviction grace period and a pool label.

```
cd terraform
terraform init -backend=false
terraform validate
terraform test
```

`terraform test` runs nine cases against a mocked provider: the two-domain plan with six nodes, the grace period rendered as an ISO 8601 duration, and seven refusals (a single subnet, a single availability domain, an unsupported Kubernetes version, too little memory, a grace under five minutes, a subnet that is not an OCID, a node image that is not an OCID).

## Deployment status

**Not deployed.** No cluster and no node pool in `terraform/` has been applied to a tenancy. CI plans against a mocked provider only, so there are no credentials and no OCI account involved. The inventory in `samples/` describes a fictional cluster.

## Limits

- The audit reads a file. It does not query the cluster, so it cannot see what is actually scheduled, the real allocatable after system pods, or whether the node image is current.
- OKEP005 compares requests against a fixed 85% of node memory. Real allocatable depends on the image, the kubelet flags and the CNI.
- Version skew is checked against the control plane only. The kubelet to API server rule is the one that matters, and this tool assumes the pool version is the kubelet version.
- Nothing here measures cost or node utilization. A pool with six idle nodes passes every rule.
