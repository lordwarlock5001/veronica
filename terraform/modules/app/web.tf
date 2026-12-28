# nginx serves the React build and forwards /api to the gateway, so the browser sees one origin.

locals {
  tls = var.acm_certificate_arn != ""

  lb_annotations = merge(
    {
      "service.beta.kubernetes.io/aws-load-balancer-type"                              = "nlb"
      "service.beta.kubernetes.io/aws-load-balancer-cross-zone-load-balancing-enabled" = "true"
    },
    local.tls ? {
      "service.beta.kubernetes.io/aws-load-balancer-ssl-cert"         = var.acm_certificate_arn
      "service.beta.kubernetes.io/aws-load-balancer-ssl-ports"        = "443"
      "service.beta.kubernetes.io/aws-load-balancer-backend-protocol" = "tcp"
    } : {}
  )
}

resource "kubernetes_deployment_v1" "web" {
  metadata {
    name      = "web-ui"
    namespace = kubernetes_namespace_v1.this.metadata[0].name
  }

  spec {
    replicas = 1

    selector {
      match_labels = { app = "web-ui" }
    }

    template {
      metadata {
        labels = { app = "web-ui" }
      }

      spec {
        automount_service_account_token = false
        enable_service_links            = false

        security_context {
          run_as_non_root = true
          run_as_user     = 101
          run_as_group    = 101
        }

        container {
          name  = "web-ui"
          image = "${var.repository_urls["web-ui"]}:${var.image_tag}"

          port {
            container_port = 8080
          }

          security_context {
            allow_privilege_escalation = false

            capabilities {
              drop = ["ALL"]
            }
          }

          resources {
            requests = { cpu = "25m", memory = "32Mi" }
            limits   = { memory = "128Mi" }
          }

          readiness_probe {
            http_get {
              path = "/healthz"
              port = 8080
            }
          }
        }
      }
    }
  }

  # nginx resolves "api-gateway" when it starts.
  depends_on = [kubernetes_service_v1.service]
}

resource "kubernetes_service_v1" "web" {
  metadata {
    name        = "web-ui"
    namespace   = kubernetes_namespace_v1.this.metadata[0].name
    annotations = local.lb_annotations
  }

  spec {
    type                        = "LoadBalancer"
    selector                    = { app = "web-ui" }
    load_balancer_source_ranges = var.allowed_cidrs

    port {
      port        = local.tls ? 443 : 80
      target_port = 8080
    }
  }
}
