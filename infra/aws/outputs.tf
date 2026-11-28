output "load_balancer_dns" {
  value = aws_lb.main.dns_name
}

output "migration_task" {
  value = aws_ecs_task_definition.app["migrate"].arn
}

output "cluster" {
  value = aws_ecs_cluster.main.name
}

output "private_subnet_ids" {
  value = aws_subnet.private[*].id
}

output "application_security_group_id" {
  value = aws_security_group.boundary["private_app"].id
}

output "postgres_endpoint" {
  value = aws_db_instance.database.endpoint
}

output "postgres_admin_secret_arn" {
  value = aws_db_instance.database.master_user_secret[0].secret_arn
}
