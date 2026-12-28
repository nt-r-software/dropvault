variable "localstack_endpoint" {
  description = "LocalStack URL. Anything that is not local is rejected."
  type        = string
  default     = "http://localhost:4566"

  validation {
    condition     = can(regex("^http://(localhost|127\\.0\\.0\\.1|localstack)(:[0-9]+)?$", var.localstack_endpoint))
    error_message = "DropVault 0.1 only deploys to LocalStack: use http://localhost, http://127.0.0.1 or http://localstack."
  }
}

variable "region" {
  description = "Region name LocalStack should simulate."
  type        = string
  default     = "eu-west-1"
}

variable "name_prefix" {
  description = "Prefix for every resource name."
  type        = string
  default     = "dropvault-local"
}
