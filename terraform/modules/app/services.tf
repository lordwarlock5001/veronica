# The five FastAPI services. Each reads /config/config.json, mounted from a Secret.

locals {
  ports = {
    "api-gateway"         = 8000
    "users"               = 8001
    "model-orchestration" = 8002
    "admin"               = 8003
    "conversations"       = 8004
  }

  url = { for name, port in local.ports : name => "http://${name}:${port}" }

  # Shared by every service that issues or verifies tokens; they must match.
  auth = {
    jwt_secret = random_password.jwt.result
    algorithms = ["HS256"]
    role_claim = "role"
    admin_role = "admin"
  }

  mongodb = {
    uri         = "mongodb://mongodb:27017"
    username    = "veronica"
    password    = random_password.mongodb.result
    auth_source = "admin"
    database    = "veronica"
  }

  configs = {
    "api-gateway" = jsonencode({
      app  = { host = "0.0.0.0", port = 8000, cors_origins = [] }
      auth = local.auth
      services = {
        users_url               = local.url["users"]
        model_orchestration_url = local.url["model-orchestration"]
        admin_url               = local.url["admin"]
        conversations_url       = local.url["conversations"]
      }
    })

    "users" = jsonencode({
      app     = { host = "0.0.0.0", port = 8001 }
      mongodb = local.mongodb
      # There is no email sender, and returning reset tokens would let anyone take over an account.
      password_reset = { return_token_in_response = false }
    })

    "model-orchestration" = jsonencode({
      app     = { host = "0.0.0.0", port = 8002 }
      mongodb = local.mongodb
      auth    = local.auth
    })

    "admin" = jsonencode({
      app  = { host = "0.0.0.0", port = 8003 }
      auth = local.auth
      services = {
        users_url               = local.url["users"]
        model_orchestration_url = local.url["model-orchestration"]
        conversations_url       = local.url["conversations"]
      }
    })

    "conversations" = jsonencode({
      app     = { host = "0.0.0.0", port = 8004 }
      mongodb = local.mongodb
      auth    = local.auth
    })
  }

  has_anthropic_key = nonsensitive(var.anthropic_api_key != "")
}

resource "kubernetes_secret_v1" "config" {
  for_each = local.ports

  metadata {
    name      = "${each.key}-config"
    namespace = kubernetes_namespace_v1.this.metadata[0].name
  }

  data = {
    "config.json" = local.configs[each.key]
  }
}

resource "kubernetes_secret_v1" "provider_keys" {
  count = local.has_anthropic_key ? 1 : 0

  metadata {
    name      = "provider-keys"
    namespace = kubernetes_namespace_v1.this.metadata[0].name
  }

  data = {
    ANTHROPIC_API_KEY = var.anthropic_api_key
  }
}

# Named after the service so the Pod Identity association can give it Bedrock access.
resource "kubernetes_service_account_v1" "model_orchestration" {
  metadata {
    name      = "model-orchestration"
    namespace = kubernetes_namespace_v1.this.metadata[0].name
  }
}

resource "kubernetes_deployment_v1" "service" {
  for_each = local.ports

  metadata {
    name      = each.key
    namespace = kubernetes_namespace_v1.this.metadata[0].name
  }

  spec {
    replicas = 1

    selector {
      match_labels = { app = each.key }
    }

    template {
      metadata {
        labels = { app = each.key }
        annotations = {
          # Restart the pod when its configuration changes.
          "veronica/config-hash" = nonsensitive(sha256(local.configs[each.key]))
        }
      }

      spec {
        service_account_name            = each.key == "model-orchestration" ? kubernetes_service_account_v1.model_orchestration.metadata[0].name : "default"
        automount_service_account_token = false
        enable_service_links            = false

        security_context {
          run_as_non_root = true
          run_as_user     = 10001
          run_as_group    = 10001
        }

        container {
          name  = each.key
          image = "${var.repository_urls[each.key]}:${var.image_tag}"

          port {
            container_port = each.value
          }

          dynamic "env_from" {
            for_each = each.key == "model-orchestration" && local.has_anthropic_key ? [1] : []

            content {
              secret_ref {
                name = kubernetes_secret_v1.provider_keys[0].metadata[0].name
              }
            }
          }

          security_context {
            allow_privilege_escalation = false

            capabilities {
              drop = ["ALL"]
            }
          }

          resources {
            requests = { cpu = "25m", memory = "128Mi" }
            limits   = { memory = "384Mi" }
          }

          readiness_probe {
            http_get {
              path = "/health"
              port = each.value
            }
            period_seconds = 10
          }

          liveness_probe {
            tcp_socket {
              port = each.value
            }
            initial_delay_seconds = 15
            period_seconds        = 30
          }

          volume_mount {
            name       = "config"
            mount_path = "/config"
            read_only  = true
          }
        }

        volume {
          name = "config"

          secret {
            secret_name = kubernetes_secret_v1.config[each.key].metadata[0].name
          }
        }
      }
    }
  }

  depends_on = [kubernetes_stateful_set_v1.mongodb]
}

# ClusterIP only: these services trust their callers and must never be exposed.
resource "kubernetes_service_v1" "service" {
  for_each = local.ports

  metadata {
    name      = each.key
    namespace = kubernetes_namespace_v1.this.metadata[0].name
  }

  spec {
    selector = { app = each.key }

    port {
      port        = each.value
      target_port = each.value
    }
  }
}
