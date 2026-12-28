output "url" {
  value = format(
    "%s://%s",
    local.tls ? "https" : "http",
    try(kubernetes_service_v1.web.status[0].load_balancer[0].ingress[0].hostname, "pending")
  )
}
