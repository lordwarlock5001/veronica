resource "kubernetes_namespace_v1" "this" {
  metadata {
    name = var.namespace
  }
}

resource "random_password" "jwt" {
  length  = 64
  special = false
}

resource "random_password" "mongodb" {
  length  = 32
  special = false
}
