# Returns and goodwill desk on Cloud Run, between Apigee and the customer's system.
#
# Validated in CI (`terraform validate`), never applied by this repository. Applying it needs a project with billing, an Apigee X organisation, and a
# network path (Interconnect or VPN) to the customer's system.

terraform {
  required_version = ">= 1.6"
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 6.0"
    }
  }
}

provider "google" {
  project = var.project_id
  region  = var.region
}

resource "google_project_service" "apis" {
  for_each = toset([
    "run.googleapis.com",
    "secretmanager.googleapis.com",
    "vpcaccess.googleapis.com",
    "artifactregistry.googleapis.com",
  ])
  service            = each.value
  disable_on_destroy = false
}

# The gateway's identity. It can read its two secrets and nothing else; it has no access to
# any Google API data.
resource "google_service_account" "gateway" {
  account_id   = "parcel-desk-gw"
  display_name = "Returns and goodwill desk MCP gateway"
}

resource "google_secret_manager_secret" "system_credential" {
  secret_id = "parcel-desk-system-credential"
  replication {
    auto {}
  }
  depends_on = [google_project_service.apis]
}

resource "google_secret_manager_secret" "token_hashes" {
  secret_id = "parcel-desk-token-hashes"
  replication {
    auto {}
  }
  depends_on = [google_project_service.apis]
}

resource "google_secret_manager_secret_iam_member" "gateway_reads" {
  for_each = {
    password = google_secret_manager_secret.system_credential.id
    registry = google_secret_manager_secret.token_hashes.id
  }
  secret_id = each.value
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.gateway.email}"
}

# Egress to the customer's system goes through the VPC, never the internet.
resource "google_vpc_access_connector" "to_onprem" {
  name          = "parcel-desk-vpc"
  region        = var.region
  network       = var.network
  ip_cidr_range = var.connector_cidr
  depends_on    = [google_project_service.apis]
}

resource "google_cloud_run_v2_service" "gateway" {
  name     = "parcel-desk"
  location = var.region
  # Only the internal load balancer that Apigee routes to can reach the service.
  ingress = "INGRESS_TRAFFIC_INTERNAL_LOAD_BALANCER"

  template {
    service_account = google_service_account.gateway.email
    # One instance: confirmations, rate limits and the cap of 5 requests at
    # once to the customer's system are kept in its memory. It is kept warm, because an instance
    # that stops forgets which submitted writes are still in doubt.
    scaling {
      min_instance_count = 1
      max_instance_count = 1
    }
    vpc_access {
      connector = google_vpc_access_connector.to_onprem.id
      egress    = "PRIVATE_RANGES_ONLY"
    }
    volumes {
      name = "registry"
      secret {
        secret = google_secret_manager_secret.token_hashes.secret_id
        items {
          version = "latest"
          path    = "tokens.json"
        }
      }
    }
    containers {
      image = "${var.region}-docker.pkg.dev/${var.project_id}/parcel-desk/gateway:${var.image_tag}"
      env {
        name  = "SYSTEM_URL"
        value = var.system_url
      }
      # The host names the gateway answers to, besides the one in RESOURCE_URL. Apigee calls it
      # by the target server's host, and any name not listed here gets a 421.
      env {
        name  = "ALLOWED_HOSTS"
        value = join(",", var.internal_hosts)
      }
      env {
        name = "SYSTEM_CREDENTIAL"
        value_source {
          secret_key_ref {
            secret  = google_secret_manager_secret.system_credential.secret_id
            version = "latest"
          }
        }
      }
      env {
        name  = "TOKENS_FILE"
        value = "/secrets/registry/tokens.json"
      }
      env {
        name  = "RESOURCE_URL"
        value = var.resource_url
      }
      volume_mounts {
        name       = "registry"
        mount_path = "/secrets/registry"
      }
      resources {
        limits = {
          cpu    = "1"
          memory = "512Mi"
        }
      }
    }
  }
  depends_on = [google_secret_manager_secret_iam_member.gateway_reads]
}
