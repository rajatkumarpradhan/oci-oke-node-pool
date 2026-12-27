import unittest
from pathlib import Path

from oke.cli import EXIT_CLEAN, EXIT_FINDINGS, EXIT_INPUT_ERROR, main
from oke.inventory import Cluster, Inventory, NodePool
from oke.rules import lint, parse_version

HERE = Path(__file__).resolve().parent.parent
CLUSTER = Cluster("prod", "v1.30.2", "ENHANCED_CLUSTER")


def pool(name="web", count=3, minimum=2, maximum=6, version="v1.30.2",
         ads=("AD-1", "AD-2"), requests=10.0, memory=32.0, eviction=600,
         labels=(), taints=()):
    return NodePool(
        name=name, node_shape="VM.Standard.E5.Flex", ocpus=4.0, memory_gbs=memory,
        node_count=count, min_size=minimum, max_size=maximum, kubernetes_version=version,
        availability_domains=tuple(ads), pod_requests_memory_gbs=requests,
        eviction_grace_seconds=eviction, labels=tuple(labels), taints=tuple(taints),
    )


def report(*pools):
    return lint(Inventory(cluster=CLUSTER, pools=tuple(pools)))


def codes(result):
    return sorted({finding.code for finding in result.findings})


class VersionTests(unittest.TestCase):
    def test_parses_a_full_version(self):
        self.assertEqual(parse_version("v1.30.2"), (1, 30, 2))

    def test_parses_a_minor_only_version(self):
        self.assertEqual(parse_version("1.29"), (1, 29, 0))

    def test_rejects_junk(self):
        self.assertIsNone(parse_version("latest"))


class CleanTests(unittest.TestCase):
    def test_a_healthy_pool_has_no_findings(self):
        self.assertEqual(report(pool()).findings, ())

    def test_the_report_counts_nodes(self):
        self.assertEqual(report(pool(count=4), pool(name="batch", count=2)).nodes, 6)


class VersionRuleTests(unittest.TestCase):
    def test_one_minor_behind_is_allowed(self):
        self.assertNotIn("OKEP001", codes(report(pool(version="v1.29.5"))))

    def test_two_minors_behind_is_flagged(self):
        self.assertIn("OKEP001", codes(report(pool(version="v1.28.4"))))

    def test_an_empty_pool_version_inherits_the_cluster(self):
        self.assertNotIn("OKEP001", codes(report(pool(version=""))))


class PlacementRuleTests(unittest.TestCase):
    def test_one_availability_domain_is_flagged(self):
        self.assertIn("OKEP002", codes(report(pool(ads=("AD-1",)))))

    def test_two_domains_are_fine(self):
        self.assertNotIn("OKEP002", codes(report(pool(ads=("AD-1", "AD-3")))))


class CountRuleTests(unittest.TestCase):
    def test_below_the_minimum_is_flagged(self):
        self.assertIn("OKEP003", codes(report(pool(count=1, minimum=2))))

    def test_above_the_maximum_is_flagged(self):
        self.assertIn("OKEP003", codes(report(pool(count=9, maximum=6))))

    def test_inside_the_bounds_is_fine(self):
        self.assertNotIn("OKEP003", codes(report(pool(count=4, minimum=2, maximum=6))))


class EvictionRuleTests(unittest.TestCase):
    def test_no_grace_on_a_multi_node_pool_is_flagged(self):
        self.assertIn("OKEP004", codes(report(pool(eviction=0))))

    def test_a_single_node_pool_is_not_flagged(self):
        self.assertNotIn("OKEP004", codes(report(pool(count=1, eviction=0))))

    def test_grace_set_is_fine(self):
        self.assertNotIn("OKEP004", codes(report(pool(eviction=3600))))


class MemoryRuleTests(unittest.TestCase):
    def test_requests_above_allocatable_are_flagged(self):
        self.assertIn("OKEP005", codes(report(pool(requests=30.0, memory=32.0))))

    def test_requests_below_allocatable_are_fine(self):
        self.assertNotIn("OKEP005", codes(report(pool(requests=20.0, memory=32.0))))


class DedicatedRuleTests(unittest.TestCase):
    def test_a_labelled_pool_without_taints_is_flagged(self):
        self.assertIn("OKEP006", codes(report(pool(labels=("app=web",)))))

    def test_a_labelled_pool_with_taints_is_fine(self):
        self.assertNotIn("OKEP006", codes(report(pool(labels=("app=web",), taints=("dedicated=web:NoSchedule",)))))

    def test_an_unlabelled_pool_is_not_flagged(self):
        self.assertNotIn("OKEP006", codes(report(pool())))


class AutoscaleRuleTests(unittest.TestCase):
    def test_a_pinned_pool_is_flagged(self):
        self.assertIn("OKEP007", codes(report(pool(minimum=3, maximum=3, count=3))))

    def test_a_pool_with_room_is_fine(self):
        self.assertNotIn("OKEP007", codes(report(pool(minimum=2, maximum=6))))


class ReportTests(unittest.TestCase):
    def test_findings_are_sorted_by_severity(self):
        result = report(pool(version="v1.28.4", labels=("app=web",)))
        self.assertEqual(result.findings[0].severity, "high")

    def test_counts_and_filtering(self):
        result = report(pool(version="v1.28.4"))
        self.assertEqual(result.counts["high"], 1)
        self.assertTrue(result.at_or_above("high"))

    def test_the_report_serialises(self):
        payload = report(pool(version="v1.28.4")).as_dict()
        self.assertEqual(payload["cluster"], "prod")
        self.assertEqual(payload["findings"][0]["code"], "OKEP001")


class CliTests(unittest.TestCase):
    def test_the_sample_cluster_reports_findings(self):
        self.assertEqual(main([str(HERE / "samples" / "cluster.json"), "--fail-on", "high"]), EXIT_FINDINGS)

    def test_json_output_is_clean(self):
        self.assertEqual(main([str(HERE / "samples" / "cluster.json"), "--json"]), EXIT_CLEAN)

    def test_a_missing_inventory_is_an_input_error(self):
        self.assertEqual(main([str(HERE / "samples" / "nope.json")]), EXIT_INPUT_ERROR)


if __name__ == "__main__":
    unittest.main()
