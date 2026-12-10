locals {
  alerting     = var.alert_email != ""
  uptime_check = var.service_url != ""
  channels     = google_monitoring_notification_channel.email[*].name
}

resource "google_monitoring_notification_channel" "email" {
  count = local.alerting ? 1 : 0

  display_name = "${var.service_name} alerts"
  type         = "email"
  labels = {
    email_address = var.alert_email
  }

  depends_on = [google_project_service.enabled]
}

resource "google_monitoring_uptime_check_config" "ready" {
  count = local.uptime_check ? 1 : 0

  display_name = "${var.service_name} ready"
  timeout      = "10s"
  period       = "300s"

  http_check {
    path         = "/health/ready"
    port         = 443
    use_ssl      = true
    validate_ssl = true
  }

  monitored_resource {
    type = "uptime_url"
    labels = {
      project_id = var.project_id
      host       = trimsuffix(trimprefix(var.service_url, "https://"), "/")
    }
  }

  depends_on = [google_project_service.enabled]
}

resource "google_monitoring_alert_policy" "down" {
  count = local.alerting && local.uptime_check ? 1 : 0

  display_name          = "${var.service_name} is down"
  combiner              = "OR"
  notification_channels = local.channels

  conditions {
    display_name = "/health/ready failing from at least 2 locations"

    condition_threshold {
      filter          = "metric.type=\"monitoring.googleapis.com/uptime_check/check_passed\" AND resource.type=\"uptime_url\" AND metric.label.check_id=\"${google_monitoring_uptime_check_config.ready[0].uptime_check_id}\""
      comparison      = "COMPARISON_GT"
      threshold_value = 1
      duration        = "0s"

      aggregations {
        alignment_period     = "600s"
        per_series_aligner   = "ALIGN_NEXT_OLDER"
        cross_series_reducer = "REDUCE_COUNT_FALSE"
        group_by_fields      = ["resource.label.host"]
      }
    }
  }
}

resource "google_monitoring_alert_policy" "server_errors" {
  count = local.alerting ? 1 : 0

  display_name          = "${var.service_name} 5xx responses"
  combiner              = "OR"
  notification_channels = local.channels

  conditions {
    display_name = "More than 5 server errors in 5 minutes"

    condition_threshold {
      filter          = "metric.type=\"run.googleapis.com/request_count\" AND resource.type=\"cloud_run_revision\" AND resource.label.service_name=\"${var.service_name}\" AND metric.label.response_code_class=\"5xx\""
      comparison      = "COMPARISON_GT"
      threshold_value = 5
      duration        = "0s"

      aggregations {
        alignment_period     = "300s"
        per_series_aligner   = "ALIGN_SUM"
        cross_series_reducer = "REDUCE_SUM"
      }
    }
  }

  depends_on = [google_project_service.enabled]
}

# Counts the "authentication failed" warnings the app logs for wrong API keys.
resource "google_logging_metric" "auth_failures" {
  name   = "${replace(var.service_name, "-", "_")}_auth_failures"
  filter = "resource.type=\"cloud_run_revision\" AND resource.labels.service_name=\"${var.service_name}\" AND jsonPayload.logger=\"app.security\" AND jsonPayload.message:\"authentication failed\""

  metric_descriptor {
    metric_kind = "DELTA"
    value_type  = "INT64"
  }

  depends_on = [google_project_service.enabled]
}

resource "google_monitoring_alert_policy" "auth_failures" {
  count = local.alerting ? 1 : 0

  display_name          = "${var.service_name} many wrong API keys"
  combiner              = "OR"
  notification_channels = local.channels

  conditions {
    display_name = "More than 50 wrong API keys in 5 minutes"

    condition_threshold {
      filter          = "metric.type=\"logging.googleapis.com/user/${google_logging_metric.auth_failures.name}\" AND resource.type=\"cloud_run_revision\""
      comparison      = "COMPARISON_GT"
      threshold_value = 50
      duration        = "0s"

      aggregations {
        alignment_period     = "300s"
        per_series_aligner   = "ALIGN_SUM"
        cross_series_reducer = "REDUCE_SUM"
      }
    }
  }
}
