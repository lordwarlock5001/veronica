# Apply after ../infra, and after the images have been pushed to ECR.

terraform {
  required_version = ">= 1.10"

  required_providers {
    kubernetes = {
      source  = "hashicorp/kubernetes"
      version = ">= 2.38, < 4.0"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.6"
    }
  }

  # State holds the generated JWT secret and database password. Keep it private.
}

data "terraform_remote_state" "infra" {
  backend = "local"

  config = {
    path = "${path.module}/../infra/terraform.tfstate"
  }
}

locals {
  infra = data.terraform_remote_state.infra.outputs
}

provider "kubernetes" {
  host                   = local.infra.cluster_endpoint
  cluster_ca_certificate = base64decode(local.infra.cluster_ca_certificate)

  exec {
    api_version = "client.authentication.k8s.io/v1beta1"
    command     = "aws"
    args        = ["eks", "get-token", "--region", local.infra.region, "--cluster-name", local.infra.cluster_name]
  }
}

module "app" {
  source = "../../../modules/app"

  namespace           = local.infra.app_namespace
  repository_urls     = local.infra.repository_urls
  allowed_cidrs       = local.infra.allowed_cidrs
  image_tag           = var.image_tag
  acm_certificate_arn = var.acm_certificate_arn
  anthropic_api_key   = var.anthropic_api_key
}
