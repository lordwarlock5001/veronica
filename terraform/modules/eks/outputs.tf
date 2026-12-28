output "cluster_name" {
  value = aws_eks_cluster.this.name

  # The app needs a usable cluster: nodes, DNS, storage driver and pod credentials.
  depends_on = [
    aws_eks_node_group.this,
    aws_eks_addon.network,
    aws_eks_addon.coredns,
    aws_eks_addon.ebs_csi,
    aws_eks_pod_identity_association.bedrock,
  ]
}

output "cluster_endpoint" {
  value = aws_eks_cluster.this.endpoint
}

output "cluster_ca_certificate" {
  value = aws_eks_cluster.this.certificate_authority[0].data
}
