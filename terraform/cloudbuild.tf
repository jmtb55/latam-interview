resource "google_cloudbuild_trigger" "deploy" {
  count = var.github_owner != "" ? 1 : 0

  name            = "${var.service_name}-deploy"
  description     = "Test, build and deploy ${var.service_name} on push"
  filename        = "cloudbuild.yaml"
  service_account = google_service_account.build.id
  ignored_files   = ["*.md", "**/*.md", "terraform/**"]

  github {
    owner = var.github_owner
    name  = var.github_repo

    push {
      branch = var.trigger_branch
    }
  }

  substitutions = {
    _REGION         = var.region
    _SERVICE        = var.service_name
    _RUNTIME_SA     = google_service_account.runtime.email
    _SQL_INSTANCE   = google_sql_database_instance.main.connection_name
    _DB_SECRET      = google_secret_manager_secret.database_url.secret_id
    _API_KEY_SECRET = google_secret_manager_secret.api_key_hashes.secret_id
  }

  depends_on = [
    google_project_iam_member.build,
    google_artifact_registry_repository_iam_member.build_writer,
    google_service_account_iam_member.build_acts_as_runtime,
  ]
}
