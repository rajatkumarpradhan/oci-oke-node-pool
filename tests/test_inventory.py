import json
import os
import tempfile
import unittest
from pathlib import Path

from oke.inventory import InventoryError, load_inventory

HERE = Path(__file__).resolve().parent.parent


def write(payload):
    handle = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
    json.dump(payload, handle)
    handle.close()
    return handle.name


def pool(**overrides):
    base = {
        "name": "web",
        "node_shape": "VM.Standard.E5.Flex",
        "node_shape_config": {"ocpus": 4, "memory_gbs": 32},
        "node_count": 3,
        "min_size": 2,
        "max_size": 6,
        "kubernetes_version": "v1.30.2",
        "availability_domains": ["AD-1", "AD-2"],
        "pod_requests_memory_gbs": 10.0,
        "eviction_grace_seconds": 600,
    }
    base.update(overrides)
    return base


def base(pools=None):
    return {
        "cluster": {"name": "prod", "kubernetes_version": "v1.30.2", "type": "ENHANCED_CLUSTER"},
        "node_pools": pools if pools is not None else [pool()],
    }


class LoadTests(unittest.TestCase):
    def test_reads_the_sample(self):
        inventory = load_inventory(HERE / "samples" / "cluster.json")
        self.assertEqual(len(inventory.pools), 2)
        self.assertEqual(inventory.node_total, 9)
        self.assertEqual(inventory.cluster.name, "prod-oke")

    def test_defaults_fill_in(self):
        inventory = load_inventory(write(base()))
        self.assertEqual(inventory.pools[0].labels, ())
        self.assertEqual(inventory.pools[0].taints, ())

    def test_allocatable_is_eighty_five_percent(self):
        inventory = load_inventory(write(base()))
        self.assertAlmostEqual(inventory.pools[0].allocatable_memory_gbs, 27.2)

    def test_a_dedicated_pool_is_one_with_labels(self):
        inventory = load_inventory(write(base(pools=[pool(labels=["app=web"])])))
        self.assertTrue(inventory.pools[0].dedicated)

    def test_a_missing_cluster_is_refused(self):
        payload = base()
        del payload["cluster"]
        with self.assertRaisesRegex(InventoryError, "missing cluster"):
            load_inventory(write(payload))

    def test_no_pools_is_refused(self):
        with self.assertRaisesRegex(InventoryError, "no node pools"):
            load_inventory(write(base(pools=[])))

    def test_duplicate_pool_names_are_refused(self):
        with self.assertRaisesRegex(InventoryError, "share a name"):
            load_inventory(write(base(pools=[pool(), pool()])))

    def test_no_availability_domains_is_refused(self):
        with self.assertRaisesRegex(InventoryError, "no availability domains"):
            load_inventory(write(base(pools=[pool(availability_domains=[])])))

    def test_min_above_max_is_refused(self):
        with self.assertRaisesRegex(InventoryError, "min_size above max_size"):
            load_inventory(write(base(pools=[pool(min_size=8, max_size=4)])))

    def test_a_pool_with_no_nodes_is_refused(self):
        with self.assertRaisesRegex(InventoryError, "no nodes"):
            load_inventory(write(base(pools=[pool(node_count=0)])))

    def test_a_negative_memory_is_refused(self):
        with self.assertRaisesRegex(InventoryError, "memory_gbs"):
            load_inventory(write(base(pools=[pool(node_shape_config={"ocpus": 4, "memory_gbs": -1})])))

    def test_a_missing_pool_name_is_refused(self):
        bad = pool()
        del bad["name"]
        with self.assertRaisesRegex(InventoryError, "missing name"):
            load_inventory(write(base(pools=[bad])))


if __name__ == "__main__":
    unittest.main()
