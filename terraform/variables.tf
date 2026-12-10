variable "project_id" {
  description = "GCP project id"
  type        = string
}

variable "region" {
  description = "Region for Cloud Run, Cloud SQL and Artifact Registry"
  type        = string
  default     = "us-central1"
}

variable "service_name" {
  description = "Base name used for the Cloud Run service and related resources"
  type        = string
  default     = "users-api"
}

variable "db_tier" {
  description = "Cloud SQL machine tier"
  type        = string
  default     = "db-f1-micro"
}

variable "deletion_protection" {
  description = "Protect the Cloud SQL instance from deletion. Set to false before terraform destroy."
  type        = bool
  default     = true
}

variable "github_owner" {
  description = "GitHub user or org that owns the repo. Leave empty to skip creating the build trigger."
  type        = string
  default     = ""
}

variable "github_repo" {
  description = "GitHub repository name"
  type        = string
  default     = ""
}

variable "trigger_branch" {
  description = "Branch regex that triggers a deploy"
  type        = string
  default     = "^main$"
}
