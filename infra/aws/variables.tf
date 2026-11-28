variable "aws_region" {
  type = string
}

variable "name" {
  type        = string
  description = "Short globally unique deployment identifier used in resource names."
  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{2,20}$", var.name))
    error_message = "Use 3 to 21 lower-case letters, digits or hyphens."
  }
}

variable "frontend_origin" {
  type        = string
  description = "The HTTPS origin of the deployed frontend."
  validation {
    condition     = can(regex("^https://[a-zA-Z0-9.-]+$", var.frontend_origin))
    error_message = "Supply an HTTPS origin without a path or trailing slash."
  }
}

variable "certificate_arn" {
  type = string
}

variable "backend_image" {
  type        = string
  description = "ECR URI of the backend image pinned by digest."
}

variable "frontend_image" {
  type        = string
  description = "ECR URI of the frontend image pinned by digest."
}

variable "runtime_secret_arns" {
  type        = map(string)
  description = "ECS environment names mapped to Secrets Manager ARNs, optionally qualified by JSON key."
  default     = {}
}

variable "runtime_secret_kms_key_arns" {
  type        = set(string)
  description = "Optional customer-managed KMS keys used by runtime secrets."
  default     = []
}

variable "start_services" {
  type        = bool
  description = "Enable tasks only after configuring secrets and running the migration task."
  default     = false
}
