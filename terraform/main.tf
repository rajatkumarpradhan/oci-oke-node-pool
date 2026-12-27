terraform {
  required_version = ">= 1.9.0"
  required_providers {
    oci = {
      source  = "oracle/oci"
      version = ">= 6.0.0"
    }
  }
}

provider "oci" {
  tenancy_ocid = var.tenancy_ocid
  region       = var.region
}

variable "tenancy_ocid" {
  description = "Tenancy OCID. Only needed for a real plan or apply."
  type        = string

  validation {
    condition     = startswith(var.tenancy_ocid, "ocid1.tenancy.")
    error_message = "the tenancy OCID must start with ocid1.tenancy."
  }
}

variable "region" {
  description = "Region identifier, for example ap-mumbai-1."
  type        = string
}

variable "compartment_id" {
  description = "Compartment for the cluster and its node pool."
  type        = string

  validation {
    condition     = startswith(var.compartment_id, "ocid1.")
    error_message = "the compartment id must look like an OCID."
  }
}

variable "vcn_id" {
  description = "VCN the cluster and nodes live in."
  type        = string

  validation {
    condition     = startswith(var.vcn_id, "ocid1.")
    error_message = "the VCN id must look like an OCID."
  }
}

variable "kubernetes_version" {
  description = "Kubernetes version for the cluster and the pool."
  type        = string
  default     = "v1.30.2"

  validation {
    condition     = can(regex("^v1\\.(2[8-9]|3[0-9])\\.[0-9]+$", var.kubernetes_version))
    error_message = "give a version like v1.30.2, one the service currently offers."
  }
}

variable "node_shape" {
  description = "Node shape for the pool."
  type        = string
  default     = "VM.Standard.E5.Flex"
}

variable "node_ocpus" {
  description = "OCPUs per node on a flexible shape."
  type        = number
  default     = 4

  validation {
    condition     = var.node_ocpus >= 1 && var.node_ocpus <= 64
    error_message = "a flexible node takes between 1 and 64 OCPUs."
  }
}

variable "node_memory_gbs" {
  description = "Memory per node on a flexible shape."
  type        = number
  default     = 32

  validation {
    condition     = var.node_memory_gbs >= 8 && var.node_memory_gbs <= 1024
    error_message = "a flexible node takes between 8 and 1024 GB."
  }
}

variable "node_count" {
  description = "Nodes per subnet."
  type        = number
  default     = 3

  validation {
    condition     = var.node_count >= 1 && var.node_count <= 50
    error_message = "a pool takes between 1 and 50 nodes per subnet."
  }
}

variable "subnet_ids" {
  description = "One subnet per availability domain, so a lost domain does not take the pool."
  type        = list(string)

  validation {
    condition     = length(var.subnet_ids) >= 2
    error_message = "give at least two subnets, one per availability domain."
  }

  validation {
    condition     = alltrue([for id in var.subnet_ids : startswith(id, "ocid1.")])
    error_message = "every subnet id must look like an OCID."
  }
}

variable "availability_domains" {
  description = "Availability domain per subnet, in the same order."
  type        = list(string)

  validation {
    condition     = length(var.availability_domains) >= 2
    error_message = "give at least two availability domains."
  }
}

variable "node_image_id" {
  description = "OCID of the OKE node image."
  type        = string

  validation {
    condition     = startswith(var.node_image_id, "ocid1.")
    error_message = "the node image id must look like an OCID."
  }
}

variable "eviction_grace_seconds" {
  description = "How long a pod gets to finish before a drain deletes it."
  type        = number
  default     = 3600

  validation {
    condition     = var.eviction_grace_seconds >= 300 && var.eviction_grace_seconds <= 86400
    error_message = "give between 300 seconds and one day of grace."
  }
}

resource "oci_containerengine_cluster" "this" {
  compartment_id     = var.compartment_id
  name               = "prod-oke"
  vcn_id             = var.vcn_id
  kubernetes_version = var.kubernetes_version
  type               = "ENHANCED_CLUSTER"

  freeform_tags = {
    managed_by = "oke-node-pool"
  }
}

# Two placement configs, one per availability domain: the pool survives losing
# a domain, which is the whole point of paying for two subnets.
resource "oci_containerengine_node_pool" "web" {
  cluster_id         = oci_containerengine_cluster.this.id
  compartment_id     = var.compartment_id
  name               = "web"
  node_shape         = var.node_shape
  kubernetes_version = var.kubernetes_version

  node_shape_config {
    ocpus         = var.node_ocpus
    memory_in_gbs = var.node_memory_gbs
  }

  node_source_details {
    source_type = "IMAGE"
    image_id    = var.node_image_id
  }

  node_config_details {
    size = var.node_count * length(var.subnet_ids)

    dynamic "placement_configs" {
      for_each = range(length(var.subnet_ids))
      content {
        availability_domain = var.availability_domains[placement_configs.value]
        subnet_id           = var.subnet_ids[placement_configs.value]
      }
    }
  }

  node_eviction_node_pool_settings {
    eviction_grace_duration              = "PT${var.eviction_grace_seconds}S"
    is_force_delete_after_grace_duration = false
  }

  initial_node_labels {
    key   = "pool"
    value = "web"
  }

  freeform_tags = {
    managed_by = "oke-node-pool"
  }
}

output "cluster_id" {
  description = "OCID of the cluster."
  value       = oci_containerengine_cluster.this.id
}

output "node_pool_id" {
  description = "OCID of the node pool."
  value       = oci_containerengine_node_pool.web.id
}

output "node_total" {
  description = "Nodes the pool creates across its placement configs."
  value       = var.node_count * length(var.subnet_ids)
}

output "placement_count" {
  description = "How many availability domains the pool is spread over."
  value       = length(var.subnet_ids)
}

output "eviction_grace" {
  description = "Grace period a drained pod gets, as a duration string."
  value       = "PT${var.eviction_grace_seconds}S"
}
