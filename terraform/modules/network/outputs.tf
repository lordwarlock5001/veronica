output "subnet_ids" {
  value = aws_subnet.public[*].id

  # Consumers need working internet routes, not just the subnets.
  depends_on = [aws_route_table_association.public]
}
