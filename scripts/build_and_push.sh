#!/usr/bin/env bash
# Build the six images and push them to ECR (run after the infra apply).
#   scripts/build_and_push.sh <image-tag> [region]
set -euo pipefail

tag="${1:?usage: build_and_push.sh <image-tag> [region]}"
region="${2:-us-east-1}"
root="$(cd "$(dirname "$0")/.." && pwd)"

account="$(aws sts get-caller-identity --query Account --output text)"
registry="${account}.dkr.ecr.${region}.amazonaws.com"

aws ecr get-login-password --region "$region" | docker login --username AWS --password-stdin "$registry"

build() {
  local name="$1" context="$2"
  # The EKS node is x86_64, even when you build on an Apple silicon Mac.
  docker build --platform linux/amd64 -t "${registry}/veronica/${name}:${tag}" "$context"
  docker push "${registry}/veronica/${name}:${tag}"
}

build web-ui "${root}/web-ui"
for service in api-gateway users model-orchestration admin conversations; do
  build "$service" "${root}/microservices/${service}"
done
