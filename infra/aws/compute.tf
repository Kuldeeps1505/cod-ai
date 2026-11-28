resource "aws_ecs_cluster" "main" {
  name = var.name
  setting {
    name  = "containerInsights"
    value = "enhanced"
  }
}

resource "aws_cloudwatch_log_group" "app" {
  name              = "/codai/${var.name}"
  retention_in_days = 30
}

locals {
  assume_ecs = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "ecs-tasks.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role" "execution" {
  name               = "${var.name}-execution"
  assume_role_policy = local.assume_ecs
}

resource "aws_iam_role_policy_attachment" "execution" {
  role       = aws_iam_role.execution.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy"
}

resource "aws_iam_role_policy" "secrets" {
  count = length(var.runtime_secret_arns) > 0 ? 1 : 0
  role  = aws_iam_role.execution.name
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = concat([{
      Effect   = "Allow"
      Action   = ["secretsmanager:GetSecretValue"]
      Resource = distinct([for arn in values(var.runtime_secret_arns) : join(":", slice(split(":", arn), 0, 7))])
      }], length(var.runtime_secret_kms_key_arns) > 0 ? [{
      Effect   = "Allow"
      Action   = ["kms:Decrypt"]
      Resource = var.runtime_secret_kms_key_arns
    }] : [])
  })
}

resource "aws_iam_role" "assets" {
  name               = "${var.name}-assets"
  assume_role_policy = local.assume_ecs
}

resource "aws_iam_role_policy" "assets" {
  role = aws_iam_role.assets.name
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["s3:ListBucket"]
      Resource = aws_s3_bucket.assets.arn
      }, {
      Effect   = "Allow"
      Action   = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"]
      Resource = [for prefix in ["assets", "versions", "exports"] : "${aws_s3_bucket.assets.arn}/${prefix}/*"]
    }]
  })
}

resource "aws_lb" "main" {
  name               = var.name
  load_balancer_type = "application"
  subnets            = aws_subnet.public[*].id
  security_groups    = [aws_security_group.boundary["alb"].id]
  idle_timeout       = 90
}

locals {
  web = {
    frontend = { port = 3000, health = "/" }
    backend  = { port = 8000, health = "/health/ready" }
  }
  processes = {
    frontend  = { cpu = 256, memory = 512, count = 2, command = [], boundary = "web" }
    backend   = { cpu = 512, memory = 1024, count = 2, command = [], boundary = "private_app" }
    worker    = { cpu = 1024, memory = 3072, count = 1, command = ["celery", "-A", "src.worker:app", "worker", "-Q", "generation,review,image_processing,batch,exports", "--concurrency=2", "--loglevel=INFO"], boundary = "private_app" }
    scheduler = { cpu = 256, memory = 512, count = 1, command = ["celery", "-A", "src.worker:app", "worker", "-Q", "maintenance", "--beat", "--schedule=/tmp/codai-beat", "--concurrency=1", "--loglevel=INFO"], boundary = "private_app" }
    migrate   = { cpu = 256, memory = 512, count = 0, command = ["python", "migrate.py"], boundary = "private_app" }
  }
  runtime_env = {
    CODAI_ENV            = "staging"
    ASSET_S3_BUCKET      = aws_s3_bucket.assets.id
    AWS_REGION           = var.aws_region
    FRONTEND_ORIGIN      = var.frontend_origin
    CORS_ALLOWED_ORIGINS = var.frontend_origin
    REDIS_URL            = "rediss://${aws_elasticache_replication_group.broker.primary_endpoint_address}:6379/0"
    FORWARDED_ALLOW_IPS  = local.vpc_cidr
    JOB_EXECUTION        = "worker"
    DB_POOL_MIN_SIZE     = "1"
    DB_POOL_MAX_SIZE     = "5"
  }
}

resource "aws_lb_target_group" "web" {
  for_each    = local.web
  name        = "${var.name}-${each.key == "frontend" ? "web" : "api"}"
  port        = each.value.port
  protocol    = "HTTP"
  target_type = "ip"
  vpc_id      = aws_vpc.main.id
  health_check {
    path = each.value.health
  }
}

resource "aws_lb_listener" "https" {
  load_balancer_arn = aws_lb.main.arn
  port              = 443
  protocol          = "HTTPS"
  ssl_policy        = "ELBSecurityPolicy-TLS13-1-2-2021-06"
  certificate_arn   = var.certificate_arn
  default_action {
    type             = "forward"
    target_group_arn = aws_lb_target_group.web["frontend"].arn
  }
}

resource "aws_lb_listener_rule" "api" {
  listener_arn = aws_lb_listener.https.arn
  priority     = 10
  action {
    type             = "forward"
    target_group_arn = aws_lb_target_group.web["backend"].arn
  }
  condition {
    path_pattern {
      values = ["/api/*"]
    }
  }
}

resource "aws_ecs_task_definition" "app" {
  for_each                 = local.processes
  family                   = "${var.name}-${each.key}"
  network_mode             = "awsvpc"
  requires_compatibilities = ["FARGATE"]
  cpu                      = each.value.cpu
  memory                   = each.value.memory
  execution_role_arn       = aws_iam_role.execution.arn
  task_role_arn            = each.key == "frontend" ? null : aws_iam_role.assets.arn
  container_definitions = jsonencode([merge({
    name         = each.key
    image        = each.key == "frontend" ? var.frontend_image : var.backend_image
    essential    = true
    stopTimeout  = 120
    environment  = [for name, value in(each.key == "frontend" ? {} : merge(local.runtime_env, { CODAI_SERVICE = "codai-${each.key}" })) : { name = name, value = value }]
    secrets      = each.key == "frontend" ? [] : [for name, arn in var.runtime_secret_arns : { name = name, valueFrom = arn }]
    portMappings = contains(keys(local.web), each.key) ? [{ containerPort = local.web[each.key].port, protocol = "tcp" }] : []
    logConfiguration = {
      logDriver = "awslogs"
      options   = { awslogs-group = aws_cloudwatch_log_group.app.name, awslogs-region = var.aws_region, awslogs-stream-prefix = each.key }
    }
  }, length(each.value.command) > 0 ? { command = each.value.command } : {})])
}

resource "aws_ecs_service" "app" {
  for_each        = { for key, process in local.processes : key => process if key != "migrate" }
  name            = "${var.name}-${each.key}"
  cluster         = aws_ecs_cluster.main.id
  task_definition = aws_ecs_task_definition.app[each.key].arn
  launch_type     = "FARGATE"
  desired_count   = var.start_services ? each.value.count : 0

  deployment_minimum_healthy_percent = each.key == "scheduler" ? 0 : 100
  deployment_maximum_percent         = each.key == "scheduler" ? 100 : 200
  deployment_circuit_breaker {
    enable   = true
    rollback = true
  }

  network_configuration {
    subnets         = aws_subnet.private[*].id
    security_groups = [aws_security_group.boundary[each.value.boundary].id]
  }

  dynamic "load_balancer" {
    for_each = contains(keys(local.web), each.key) ? [local.web[each.key]] : []
    content {
      target_group_arn = aws_lb_target_group.web[each.key].arn
      container_name   = each.key
      container_port   = load_balancer.value.port
    }
  }
  depends_on = [aws_lb_listener_rule.api]
}
