variable "table_name" {
  description = "Name of the DynamoDB table."
  type        = string
}

variable "point_in_time_recovery" {
  description = "Continuous backups. Billed on real AWS, so off by default."
  type        = bool
  default     = false
}
