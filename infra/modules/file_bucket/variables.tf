variable "bucket_name" {
  description = "Bucket name: 3-63 lowercase letters, digits or hyphens."
  type        = string

  validation {
    condition     = can(regex("^[a-z0-9][a-z0-9-]{1,61}[a-z0-9]$", var.bucket_name))
    error_message = "Use 3-63 lowercase letters, digits or hyphens, starting and ending with a letter or digit."
  }
}

variable "force_destroy" {
  description = "Allow destroying the bucket while it still holds files."
  type        = bool
  default     = false
}
