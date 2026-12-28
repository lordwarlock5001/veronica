# A single MongoDB pod on an encrypted EBS volume: enough for one user, not highly available.

resource "kubernetes_storage_class_v1" "gp3" {
  metadata {
    name = "veronica-gp3"
  }

  storage_provisioner    = "ebs.csi.aws.com"
  volume_binding_mode    = "WaitForFirstConsumer"
  allow_volume_expansion = true
  reclaim_policy         = "Delete"

  parameters = {
    type      = "gp3"
    encrypted = "true"
  }
}

resource "kubernetes_secret_v1" "mongodb" {
  metadata {
    name      = "mongodb"
    namespace = kubernetes_namespace_v1.this.metadata[0].name
  }

  data = {
    MONGO_INITDB_ROOT_USERNAME = "veronica"
    MONGO_INITDB_ROOT_PASSWORD = random_password.mongodb.result
  }
}

resource "kubernetes_service_v1" "mongodb" {
  metadata {
    name      = "mongodb"
    namespace = kubernetes_namespace_v1.this.metadata[0].name
  }

  spec {
    cluster_ip = "None"
    selector   = { app = "mongodb" }

    port {
      port        = 27017
      target_port = 27017
    }
  }
}

resource "kubernetes_stateful_set_v1" "mongodb" {
  metadata {
    name      = "mongodb"
    namespace = kubernetes_namespace_v1.this.metadata[0].name
  }

  spec {
    service_name = kubernetes_service_v1.mongodb.metadata[0].name
    replicas     = 1

    selector {
      match_labels = { app = "mongodb" }
    }

    template {
      metadata {
        labels = { app = "mongodb" }
      }

      spec {
        automount_service_account_token = false
        enable_service_links            = false

        security_context {
          fs_group = 999
        }

        container {
          name  = "mongodb"
          image = var.mongodb_image

          port {
            container_port = 27017
          }

          env_from {
            secret_ref {
              name = kubernetes_secret_v1.mongodb.metadata[0].name
            }
          }

          resources {
            requests = { cpu = "100m", memory = "384Mi" }
            limits   = { memory = "1Gi" }
          }

          readiness_probe {
            tcp_socket {
              port = 27017
            }
            period_seconds = 10
          }

          volume_mount {
            name       = "data"
            mount_path = "/data/db"
          }
        }
      }
    }

    volume_claim_template {
      metadata {
        name = "data"
      }

      spec {
        access_modes       = ["ReadWriteOnce"]
        storage_class_name = kubernetes_storage_class_v1.gp3.metadata[0].name

        resources {
          requests = { storage = "${var.mongodb_storage_gb}Gi" }
        }
      }
    }
  }
}
