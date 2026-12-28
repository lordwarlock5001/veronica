variable "region" {
  type    = string
  default = "us-east-1"
}

variable "cluster_name" {
  type    = string
  default = "veronica-dev"
}

variable "kubernetes_version" {
  type    = string
  default = "1.36"
}

variable "node_instance_type" {
  description = "t3.medium (2 vCPU, 4 GiB) fits the whole app for one user."
  type        = string
  default     = "t3.medium"
}

variable "app_namespace" {
  type    = string
  default = "veronica"
}

variable "allowed_cidrs" {
  description = "Who may reach the app and the Kubernetes API, e.g. [\"203.0.113.7/32\"] (your public IP)."
  type        = list(string)

  validation {
    condition = length(var.allowed_cidrs) > 0 && alltrue([
      for c in var.allowed_cidrs : can(cidrhost(c, 0)) && !endswith(c, "/0")
    ])
    error_message = "Give at least one valid CIDR, and do not open the app to the whole internet."
  }
}
