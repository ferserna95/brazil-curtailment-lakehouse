variable "project" {
  description = "Prefix for resource names and value of the project tag."
  type        = string
  default     = "br-curtailment"
}

variable "region" {
  description = "AWS region. The source bucket is in us-east-1."
  type        = string
  default     = "us-east-1"
}

variable "budget_limit_usd" {
  description = "Monthly cost budget for the account, in USD."
  type        = number
  default     = 4
}

variable "alert_email" {
  description = "Address that receives budget and pipeline alerts."
  type        = string

  validation {
    condition     = can(regex("^[^@ ]+@[^@ ]+\\.[^@ ]+$", var.alert_email))
    error_message = "alert_email must be an email address."
  }
}

variable "github_oidc_subject" {
  description = "Exact 'sub' claim GitHub sends for the branch that may deploy."
  type        = string

  validation {
    condition     = startswith(var.github_oidc_subject, "repo:") && !strcontains(var.github_oidc_subject, "*")
    error_message = "github_oidc_subject must be an exact repo: subject, without wildcards."
  }
}

variable "create_github_oidc_provider" {
  description = "Set to true only if the account has no GitHub OIDC provider yet."
  type        = bool
  default     = false
}

variable "schedule_enabled" {
  description = "Turns the daily run on. Off by default, because it spends money every day."
  type        = bool
  default     = false
}

variable "glue_monthly_limit_usd" {
  description = "The daily run does not start a Glue load that could take the month above this."
  type        = number
  default     = 2

  validation {
    condition     = var.glue_monthly_limit_usd <= 3
    error_message = "Leave room for the other services inside the USD 4 budget."
  }
}

variable "stale_days" {
  description = "Days without changes in the ONS files before a warning."
  type        = number
  default     = 4
}

variable "dashboard_origin" {
  description = "Site whose pages may call the API from a browser."
  type        = string
  default     = "https://ferserna95.github.io"
}
