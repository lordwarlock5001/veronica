variable "name" {
  description = "Cluster name, used to name and tag the network."
  type        = string
}

variable "vpc_cidr" {
  type    = string
  default = "10.0.0.0/16"
}
