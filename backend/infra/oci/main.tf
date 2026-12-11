terraform {
  required_providers {
    oci = {
      source  = "oracle/oci"
      version = ">= 5.0.0"
    }
  }
}

# Auth comes from ~/.oci/config (DEFAULT profile) — no secrets live in this repo.
provider "oci" {
  region = "ap-hyderabad-1"
}

variable "tenancy_ocid" {
  default = "ocid1.tenancy.oc1..aaaaaaaakbl2ympcyjer4yh24b2bwnuc2lxatuzgfwp7s2bub2z6e4onmqca"
}

variable "ssh_public_key_path" {
  default = "C:/Users/HEET CHOKSHI/.oci/jarvis_vm_key.pub"
}

# Everything lives in the root compartment — fine for a single personal VM.
locals {
  compartment_id = var.tenancy_ocid
}

data "oci_identity_availability_domains" "ads" {
  compartment_id = local.compartment_id
}

resource "oci_core_vcn" "jarvis_vcn" {
  compartment_id = local.compartment_id
  cidr_blocks    = ["10.0.0.0/16"]
  display_name   = "jarvis-vcn"
  dns_label      = "jarvisvcn"
}

resource "oci_core_internet_gateway" "jarvis_igw" {
  compartment_id = local.compartment_id
  vcn_id         = oci_core_vcn.jarvis_vcn.id
  display_name   = "jarvis-igw"
  enabled        = true
}

resource "oci_core_route_table" "jarvis_rt" {
  compartment_id = local.compartment_id
  vcn_id         = oci_core_vcn.jarvis_vcn.id
  display_name   = "jarvis-route-table"

  route_rules {
    destination       = "0.0.0.0/0"
    network_entity_id  = oci_core_internet_gateway.jarvis_igw.id
  }
}

# Two-server architecture, one shared network:
#   - 22:   SSH, both servers
#   - 8000: Jarvis backend's FastAPI endpoint (agent engine + Ollama) —
#           lives on the paid VM (jarvis_backend_paid), which has the RAM
#           headroom Ollama actually needs. Ollama itself (port 11434) is
#           only ever called over localhost by the FastAPI process, so it
#           never needs a security list rule of its own.
#   - 3000: Mission OS, the lightweight frontend — lives on the free
#           E2.1.Micro VM (mission_os_frontend), which is plenty for a
#           Node server with no local-LLM workload.
resource "oci_core_security_list" "jarvis_sl" {
  compartment_id = local.compartment_id
  vcn_id         = oci_core_vcn.jarvis_vcn.id
  display_name   = "jarvis-security-list"

  egress_security_rules {
    destination = "0.0.0.0/0"
    protocol    = "all"
  }

  ingress_security_rules {
    source   = "0.0.0.0/0"
    protocol = "6" # TCP
    tcp_options {
      min = 22
      max = 22
    }
  }

  ingress_security_rules {
    source   = "0.0.0.0/0"
    protocol = "6" # TCP
    tcp_options {
      min = 8000
      max = 8000
    }
  }

  ingress_security_rules {
    source   = "0.0.0.0/0"
    protocol = "6" # TCP
    tcp_options {
      min = 3000
      max = 3000
    }
  }

  # 80: nginx reverse proxy, both servers (additive — the direct 8000/3000
  # rules above stay open too, since VITE_API_URL is baked into the
  # frontend build at :8000 and changing it means a rebuild+CORS update).
  ingress_security_rules {
    source   = "0.0.0.0/0"
    protocol = "6" # TCP
    tcp_options {
      min = 80
      max = 80
    }
  }

  # 443: reserved for when a real domain points here and Certbot can issue
  # a trusted cert — not used yet.
  ingress_security_rules {
    source   = "0.0.0.0/0"
    protocol = "6" # TCP
    tcp_options {
      min = 443
      max = 443
    }
  }
}

resource "oci_core_subnet" "jarvis_subnet" {
  compartment_id             = local.compartment_id
  vcn_id                     = oci_core_vcn.jarvis_vcn.id
  cidr_block                 = "10.0.1.0/24"
  display_name               = "jarvis-subnet"
  dns_label                  = "jarvissub"
  route_table_id             = oci_core_route_table.jarvis_rt.id
  security_list_ids          = [oci_core_security_list.jarvis_sl.id]
  prohibit_public_ip_on_vnic = false
}

# ── Mission OS frontend — free, lightweight ──────────────────────────────
# VM.Standard.E2.1.Micro: 1 OCPU / 1GB, Always Free, FIXED shape (no
# shape_config block allowed). Enough for a Node server with no local-LLM
# workload. Was never actually created (an earlier apply attempt failed
# mid-run due to a disk-space crash on this machine, unrelated to OCI) —
# this is a fresh resource, not a rename of anything live.
data "oci_core_images" "ubuntu_e2" {
  compartment_id           = local.compartment_id
  operating_system         = "Canonical Ubuntu"
  operating_system_version = "22.04"
  shape                    = "VM.Standard.E2.1.Micro"
  sort_by                  = "TIMECREATED"
  sort_order               = "DESC"
}

resource "oci_core_instance" "mission_os_frontend" {
  compartment_id      = local.compartment_id
  availability_domain = data.oci_identity_availability_domains.ads.availability_domains[0].name
  display_name        = "mission-os-frontend"
  shape                = "VM.Standard.E2.1.Micro"

  create_vnic_details {
    subnet_id        = oci_core_subnet.jarvis_subnet.id
    assign_public_ip = true
  }

  source_details {
    source_type = "image"
    source_id   = data.oci_core_images.ubuntu_e2.images[0].id
  }

  metadata = {
    ssh_authorized_keys = file(var.ssh_public_key_path)
  }
}

output "mission_os_frontend_public_ip" {
  value = oci_core_instance.mission_os_frontend.public_ip
}

# ── Jarvis backend — paid, handles all AI work ───────────────────────────
# VM.Standard3.Flex, 2 OCPU / 8GB. Runs the FastAPI agent engine (tools.py,
# rag.py, engine.py) AND Ollama locally — Ollama needs real RAM to hold a
# model in memory, which is exactly why this isn't on the 1GB free VM.
# Still billable (not an Always Free shape) — this was originally stood up
# as a stand-in while the free ARM shape (A1.Flex) was capacity-exhausted
# in this region; it's now the intended permanent home for the AI
# workload given Ollama's RAM requirement, but it still costs money, so
# keep an eye on usage via Billing & Cost Management.
#
# `moved` keeps this LIVE instance's state intact under its new, accurate
# name — without this, Terraform would plan to destroy and recreate it.
moved {
  from = oci_core_instance.jarvis_backend_temp_paid
  to   = oci_core_instance.jarvis_backend_paid
}

data "oci_core_images" "ubuntu_x86" {
  compartment_id           = local.compartment_id
  operating_system         = "Canonical Ubuntu"
  operating_system_version = "22.04"
  shape                    = "VM.Standard3.Flex"
  sort_by                  = "TIMECREATED"
  sort_order               = "DESC"
}

resource "oci_core_instance" "jarvis_backend_paid" {
  compartment_id      = local.compartment_id
  availability_domain = data.oci_identity_availability_domains.ads.availability_domains[0].name
  display_name        = "jarvis-backend-PAID"
  shape                = "VM.Standard3.Flex"

  shape_config {
    ocpus         = 2
    memory_in_gbs = 8
  }

  create_vnic_details {
    subnet_id        = oci_core_subnet.jarvis_subnet.id
    assign_public_ip = true
  }

  source_details {
    source_type = "image"
    source_id   = data.oci_core_images.ubuntu_x86.images[0].id
  }

  metadata = {
    ssh_authorized_keys = file(var.ssh_public_key_path)
  }
}

output "jarvis_backend_paid_public_ip" {
  value = oci_core_instance.jarvis_backend_paid.public_ip
}

# ── Jarvis backend — ARM free tier, capacity retry ───────────────────────
# VM.Standard.A1.Flex, 1 OCPU / 6GB, Always Free. Historically failed with
# "Out of host capacity" every time it was tried (see jarvis_backend_paid's
# comment above) — kept here so a retry loop can keep attempting
# `terraform apply -target=oci_core_instance.jarvis_backend_arm_free` until
# OCI finally has free ARM capacity in this region. Not wired into any
# deployment yet — once it exists, decide whether to migrate the backend
# here and drop jarvis_backend_paid's ongoing cost.
data "oci_core_images" "ubuntu_arm" {
  compartment_id           = local.compartment_id
  operating_system         = "Canonical Ubuntu"
  operating_system_version = "22.04"
  shape                    = "VM.Standard.A1.Flex"
  sort_by                  = "TIMECREATED"
  sort_order               = "DESC"
}

resource "oci_core_instance" "jarvis_backend_arm_free" {
  compartment_id      = local.compartment_id
  availability_domain = data.oci_identity_availability_domains.ads.availability_domains[0].name
  display_name         = "jarvis-backend-arm-free"
  shape                = "VM.Standard.A1.Flex"

  shape_config {
    ocpus         = 1
    memory_in_gbs = 6
  }

  create_vnic_details {
    subnet_id        = oci_core_subnet.jarvis_subnet.id
    assign_public_ip = true
  }

  source_details {
    source_type = "image"
    source_id   = data.oci_core_images.ubuntu_arm.images[0].id
  }

  metadata = {
    ssh_authorized_keys = file(var.ssh_public_key_path)
  }
}

output "jarvis_backend_arm_free_public_ip" {
  value = oci_core_instance.jarvis_backend_arm_free.public_ip
}
