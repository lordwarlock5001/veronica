variable "image_tag" {
  description = "Tag pushed by scripts/build_and_push.sh."
  type        = string
}

variable "acm_certificate_arn" {
  description = "ACM certificate for your domain. Empty: the app is served over plain HTTP."
  type        = string
  default     = ""
}

variable "anthropic_api_key" {
  description = "Optional. Set it with TF_VAR_anthropic_api_key rather than in a file."
  type        = string
  default     = ""
  sensitive   = true
}
