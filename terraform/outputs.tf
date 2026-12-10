output "image_repository" {
  value = "${var.region}-docker.pkg.dev/${var.project_id}/${google_artifact_registry_repository.images.repository_id}"
}

output "sql_connection_name" {
  value = google_sql_database_instance.main.connection_name
}

output "runtime_service_account" {
  value = google_service_account.runtime.email
}

output "ci_service_account" {
  value = google_service_account.ci.email
}

output "build_service_account" {
  value = google_service_account.build.email
}

output "database_url_secret" {
  value = google_secret_manager_secret.database_url.secret_id
}

output "api_key_hashes_secret" {
  value = google_secret_manager_secret.api_key_hashes.secret_id
}

output "api_key" {
  description = "API key for clients. Read it with: terraform output -raw api_key"
  value       = local.api_key
  sensitive   = true
}
