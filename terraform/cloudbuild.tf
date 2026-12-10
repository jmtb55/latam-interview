resource "google_cloudbuild_trigger" "deploy" {
  count = var.github_owner != "" ? 1 : 0

  name            = "${var.service_name}-deploy"
  description     = "Test, build and deploy ${var.service_name} on push"
  filename        = "cloudbuild.yaml"
  service_account = google_service_account.build.id
  ignored_files   = ["*.md", "**/*.md", "terraform/**", "cloudbuild-pr.yaml"]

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
    _MIN_INSTANCES  = tostring(var.min_instances)
  }

  depends_on = [
    google_project_iam_member.build,
    google_artifact_registry_repository_iam_member.build_writer,
    google_service_account_iam_member.build_acts_as_runtime,
  ]
}

# Pull requests run the checks only, as an account that can write logs and
# nothing else. Builds for PRs from outside contributors need a /gcbrun
# comment from a collaborator before they run.
resource "google_cloudbuild_trigger" "pull_request" {
  count = var.github_owner != "" ? 1 : 0

  name            = "${var.service_name}-pr"
  description     = "Lint, test and scan pull requests to ${var.trigger_branch}"
  filename        = "cloudbuild-pr.yaml"
  service_account = google_service_account.ci.id
  ignored_files   = ["*.md", "**/*.md", "terraform/**"]

  github {
    owner = var.github_owner
    name  = var.github_repo

    pull_request {
      branch          = var.trigger_branch
      comment_control = "COMMENTS_ENABLED_FOR_EXTERNAL_CONTRIBUTORS_ONLY"
    }
  }

  depends_on = [google_project_iam_member.ci_log_writer]
}
