resource "random_password" "api_key" {
  length  = 40
  special = false
}

locals {
  api_key = "uapi_${random_password.api_key.result}"
}

# Only the SHA-256 of the key is stored where the service can read it.
resource "google_secret_manager_secret" "api_key_hashes" {
  secret_id = "${var.service_name}-api-key-hashes"

  replication {
    auto {}
  }

  depends_on = [google_project_service.enabled]
}

resource "google_secret_manager_secret_version" "api_key_hashes" {
  secret      = google_secret_manager_secret.api_key_hashes.id
  secret_data = sha256(local.api_key)
}
