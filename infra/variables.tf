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
