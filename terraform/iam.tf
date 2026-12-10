resource "google_service_account" "runtime" {
  account_id   = "${var.service_name}-run"
  display_name = "${var.service_name} runtime"
  description  = "Identity of the Cloud Run service and the migration job"

  depends_on = [google_project_service.enabled]
}

resource "google_project_iam_member" "runtime_sql_client" {
  project = var.project_id
  role    = "roles/cloudsql.client"
  member  = google_service_account.runtime.member
}

resource "google_secret_manager_secret_iam_member" "runtime_database_url" {
  secret_id = google_secret_manager_secret.database_url.id
  role      = "roles/secretmanager.secretAccessor"
  member    = google_service_account.runtime.member
}

resource "google_secret_manager_secret_iam_member" "runtime_api_key_hashes" {
  secret_id = google_secret_manager_secret.api_key_hashes.id
  role      = "roles/secretmanager.secretAccessor"
  member    = google_service_account.runtime.member
}

resource "google_service_account" "build" {
  account_id   = "${var.service_name}-build"
  display_name = "${var.service_name} Cloud Build"
  description  = "Runs the CI/CD pipeline in cloudbuild.yaml"

  depends_on = [google_project_service.enabled]
}

resource "google_project_iam_member" "build" {
  for_each = toset([
    "roles/logging.logWriter",
    "roles/run.admin",
  ])

  project = var.project_id
  role    = each.value
  member  = google_service_account.build.member
}

resource "google_artifact_registry_repository_iam_member" "build_writer" {
  repository = google_artifact_registry_repository.images.name
  location   = google_artifact_registry_repository.images.location
  role       = "roles/artifactregistry.writer"
  member     = google_service_account.build.member
}

resource "google_service_account_iam_member" "build_acts_as_runtime" {
  service_account_id = google_service_account.runtime.name
  role               = "roles/iam.serviceAccountUser"
  member             = google_service_account.build.member
}

resource "google_service_account" "ci" {
  account_id   = "${var.service_name}-ci"
  display_name = "${var.service_name} pull request checks"
  description  = "Runs cloudbuild-pr.yaml. Can only write build logs."

  depends_on = [google_project_service.enabled]
}

resource "google_project_iam_member" "ci_log_writer" {
  project = var.project_id
  role    = "roles/logging.logWriter"
  member  = google_service_account.ci.member
}
