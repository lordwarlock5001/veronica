output "region" {
  value = var.region
}

output "cluster_name" {
  value = module.eks.cluster_name
}

output "cluster_endpoint" {
  value = module.eks.cluster_endpoint
}

output "cluster_ca_certificate" {
  value = module.eks.cluster_ca_certificate
}

output "repository_urls" {
  value = module.ecr.repository_urls
}

output "app_namespace" {
  value = var.app_namespace
}

output "allowed_cidrs" {
  value = var.allowed_cidrs
}

output "kubeconfig_command" {
  value = "aws eks update-kubeconfig --region ${var.region} --name ${module.eks.cluster_name}"
}
