# State lives in a private, versioned GCS bucket (it contains the database
# password and the API key). The bucket name is passed at init time:
#   terraform init -backend-config="bucket=<project-id>-tfstate"
terraform {
  backend "gcs" {
    prefix = "users-api"
  }
}
