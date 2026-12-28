terraform {
  required_version = ">= 1.10"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }

  # State is local (terraform.tfstate in this folder). Keep it safe and out of git.
}

provider "aws" {
  region = var.region

  default_tags {
    tags = {
      Project     = "veronica"
      Environment = "dev"
      ManagedBy   = "terraform"
    }
  }
}

module "network" {
  source = "../../../modules/network"
  name   = var.cluster_name
}

module "eks" {
  source = "../../../modules/eks"

  name               = var.cluster_name
  kubernetes_version = var.kubernetes_version
  subnet_ids         = module.network.subnet_ids
  allowed_cidrs      = var.allowed_cidrs
  node_instance_type = var.node_instance_type
  app_namespace      = var.app_namespace
}

module "ecr" {
  source = "../../../modules/ecr"

  prefix = "veronica"
  repositories = [
    "web-ui",
    "api-gateway",
    "users",
    "model-orchestration",
    "admin",
    "conversations",
  ]
}
