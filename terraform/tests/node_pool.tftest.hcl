# The provider is mocked, so the plan runs without credentials or a tenancy.
mock_provider "oci" {}

variables {
  tenancy_ocid   = "ocid1.tenancy.oc1..aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
  region         = "ap-mumbai-1"
  compartment_id = "ocid1.compartment.oc1..aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
  vcn_id         = "ocid1.vcn.oc1.ap-mumbai-1.aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
  subnet_ids = [
    "ocid1.subnet.oc1.ap-mumbai-1.aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    "ocid1.subnet.oc1.ap-mumbai-1.aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaab",
  ]
  availability_domains = ["AD-1", "AD-2"]
  node_image_id        = "ocid1.image.oc1.ap-mumbai-1.aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
}

run "plans_a_pool_across_two_domains" {
  command = plan

  assert {
    condition     = output.placement_count == 2
    error_message = "two subnets mean two placement configs."
  }

  assert {
    condition     = output.node_total == 6
    error_message = "three nodes per subnet across two subnets is six."
  }

  assert {
    condition     = oci_containerengine_node_pool.web.node_config_details[0].size == 6
    error_message = "the pool size matches the placement count."
  }

  assert {
    condition     = oci_containerengine_cluster.this.kubernetes_version == "v1.30.2"
    error_message = "the cluster takes the default version."
  }
}

run "the_eviction_grace_is_rendered_as_a_duration" {
  command = plan

  variables {
    eviction_grace_seconds = 1800
  }

  assert {
    condition     = output.eviction_grace == "PT1800S"
    error_message = "the grace period is an ISO 8601 duration."
  }
}

run "rejects_a_single_subnet" {
  command = plan

  variables {
    subnet_ids = ["ocid1.subnet.oc1.ap-mumbai-1.aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"]
  }

  expect_failures = [var.subnet_ids]
}

run "rejects_a_single_availability_domain" {
  command = plan

  variables {
    availability_domains = ["AD-1"]
  }

  expect_failures = [var.availability_domains]
}

run "rejects_an_unsupported_kubernetes_version" {
  command = plan

  variables {
    kubernetes_version = "v1.19.0"
  }

  expect_failures = [var.kubernetes_version]
}

run "rejects_too_little_memory" {
  command = plan

  variables {
    node_memory_gbs = 4
  }

  expect_failures = [var.node_memory_gbs]
}

run "rejects_a_grace_shorter_than_five_minutes" {
  command = plan

  variables {
    eviction_grace_seconds = 60
  }

  expect_failures = [var.eviction_grace_seconds]
}

run "rejects_a_subnet_that_is_not_an_ocid" {
  command = plan

  variables {
    subnet_ids = ["subnet-a", "subnet-b"]
  }

  expect_failures = [var.subnet_ids]
}

run "rejects_a_node_image_that_is_not_an_ocid" {
  command = plan

  variables {
    node_image_id = "latest"
  }

  expect_failures = [var.node_image_id]
}
