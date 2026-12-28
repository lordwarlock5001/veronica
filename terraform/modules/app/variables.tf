variable "namespace" {
  type = string
}

variable "repository_urls" {
  type = map(string)
}

variable "image_tag" {
  type = string
}

variable "allowed_cidrs" {
  type = list(string)
}

variable "acm_certificate_arn" {
  type    = string
  default = ""
}

variable "anthropic_api_key" {
  type      = string
  default   = ""
  sensitive = true
}

variable "mongodb_image" {
  type    = string
  default = "mongo:8.0"
}

variable "mongodb_storage_gb" {
  type    = number
  default = 10
}
