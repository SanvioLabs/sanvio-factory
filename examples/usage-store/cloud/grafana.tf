# The team's Grafana (SPEC-004 REQ-022, REQ-023): the image from ../Dockerfile on a container service,
# reading general bundles and heartbeats from the bucket with its own role, and nothing detailed. Sign-in is
# only through the owner's identity provider; there's no password login and no anonymous view.
#
# Grafana's own database lives in the task's storage, so a restart rebuilds it from the provisioning files.
# Dashboards, data source and alert rules come back as they were; alert history doesn't, so a restart sends
# each alert that's still firing once more.

resource "aws_ecr_repository" "grafana" {
  name                 = "${var.name}-grafana"
  image_tag_mutability = "IMMUTABLE"
  image_scanning_configuration {
    scan_on_push = true
  }
}

resource "aws_ecs_cluster" "usage" {
  name = var.name
}

resource "aws_cloudwatch_log_group" "grafana" {
  name              = "/ecs/${var.name}-grafana"
  retention_in_days = 30
}

data "aws_iam_policy_document" "ecs_trust" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["ecs-tasks.amazonaws.com"]
    }
  }
}

# What starts the task: pulls the image, writes logs, and hands it the two secrets by reference.
resource "aws_iam_role" "grafana_execution" {
  name               = "${var.name}-grafana-execution"
  assume_role_policy = data.aws_iam_policy_document.ecs_trust.json
}

resource "aws_iam_role_policy_attachment" "grafana_execution" {
  role       = aws_iam_role.grafana_execution.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy"
}

data "aws_iam_policy_document" "grafana_secrets" {
  statement {
    actions   = ["secretsmanager:GetSecretValue"]
    resources = compact([var.oauth.client_secret_arn, var.alert_webhook_secret_arn, var.secret_key_secret_arn])
  }
}

resource "aws_iam_role_policy" "grafana_secrets" {
  role   = aws_iam_role.grafana_execution.id
  policy = data.aws_iam_policy_document.grafana_secrets.json
}

# What Grafana reads with: general bundles, heartbeats and the shape files. No detailed/ and no key.
resource "aws_iam_role" "grafana_task" {
  name               = "${var.name}-grafana-task"
  assume_role_policy = data.aws_iam_policy_document.ecs_trust.json
}

data "aws_iam_policy_document" "grafana_task" {
  statement {
    actions = ["s3:GetObject"]
    resources = [
      "${local.accepted}/*/*/general/*",
      "${local.accepted}/*/heartbeat/*",
      "${local.accepted}/_shape/*",
    ]
  }
  statement {
    actions   = ["s3:ListBucket"]
    resources = [local.bucket]
    condition {
      test     = "StringLike"
      variable = "s3:prefix"
      values   = ["${local.prefix}/accepted/*"]
    }
  }
}

resource "aws_iam_role_policy" "grafana_task" {
  role   = aws_iam_role.grafana_task.id
  policy = data.aws_iam_policy_document.grafana_task.json
}

locals {
  # Where the task runs, and so where its database's mount targets go.
  grafana_subnets = var.grafana_public_ip ? var.public_subnet_ids : var.private_subnet_ids
}

# Grafana's own database, which holds its alert state and what it has already notified. On the task's disk it
# was lost with each new task, so every deploy or restart sent each firing alert again (REQ-015 says once).
# On EFS it outlives the task. Only the Grafana task mounts it, through one access point, as Grafana's user.
resource "aws_efs_file_system" "grafana" {
  creation_token = "${var.name}-grafana"
  encrypted      = true
  tags           = { Name = "${var.name}-grafana" }
}

resource "aws_efs_access_point" "grafana" {
  file_system_id = aws_efs_file_system.grafana.id
  posix_user {
    uid = 472
    gid = 0
  }
  root_directory {
    path = "/grafana"
    creation_info {
      owner_uid   = 472
      owner_gid   = 0
      permissions = "0750"
    }
  }
}

data "aws_iam_policy_document" "grafana_efs" {
  statement {
    sid       = "GrafanaMountsThroughItsAccessPoint"
    actions   = ["elasticfilesystem:ClientMount", "elasticfilesystem:ClientWrite"]
    resources = [aws_efs_file_system.grafana.arn]
    principals {
      type        = "AWS"
      identifiers = [aws_iam_role.grafana_task.arn]
    }
    condition {
      test     = "StringEquals"
      variable = "elasticfilesystem:AccessPointArn"
      values   = [aws_efs_access_point.grafana.arn]
    }
  }
  statement {
    sid       = "EncryptedInTransitOnly"
    effect    = "Deny"
    actions   = ["*"]
    resources = [aws_efs_file_system.grafana.arn]
    principals {
      type        = "AWS"
      identifiers = ["*"]
    }
    condition {
      test     = "Bool"
      variable = "aws:SecureTransport"
      values   = ["false"]
    }
  }
}

resource "aws_efs_file_system_policy" "grafana" {
  file_system_id = aws_efs_file_system.grafana.id
  policy         = data.aws_iam_policy_document.grafana_efs.json
}

resource "aws_security_group" "grafana_efs" {
  name   = "${var.name}-grafana-efs"
  vpc_id = var.vpc_id
}

resource "aws_vpc_security_group_ingress_rule" "grafana_efs" {
  security_group_id            = aws_security_group.grafana_efs.id
  referenced_security_group_id = aws_security_group.grafana.id
  ip_protocol                  = "tcp"
  from_port                    = 2049
  to_port                      = 2049
}

# One mount target in each subnet the task can run in, one subnet per availability zone.
resource "aws_efs_mount_target" "grafana" {
  count           = length(local.grafana_subnets)
  file_system_id  = aws_efs_file_system.grafana.id
  subnet_id       = local.grafana_subnets[count.index]
  security_groups = [aws_security_group.grafana_efs.id]
}

resource "aws_ecs_task_definition" "grafana" {
  family                   = "${var.name}-grafana"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = 512
  memory                   = 1024
  execution_role_arn       = aws_iam_role.grafana_execution.arn
  task_role_arn            = aws_iam_role.grafana_task.arn
  runtime_platform {
    operating_system_family = "LINUX"
    cpu_architecture        = "ARM64"
  }
  volume {
    name = "grafana-data"
    efs_volume_configuration {
      file_system_id     = aws_efs_file_system.grafana.id
      transit_encryption = "ENABLED"
      authorization_config {
        access_point_id = aws_efs_access_point.grafana.id
        iam             = "ENABLED"
      }
    }
  }
  container_definitions = jsonencode([{
    name         = "grafana"
    image        = var.grafana_image
    essential    = true
    portMappings = [{ containerPort = 3000, protocol = "tcp" }]
    environment = [
      { name = "USAGE_ROOT", value = "s3://${aws_s3_bucket.store.id}/${local.prefix}" },
      # The bucket needs these first: DuckDB's S3 and cloud-credential extensions, loaded from the folder
      # the image put them in, never fetched, and a secret that takes the task role's credentials from the
      # environment. It names no key. REFRESH auto fetches the role's credentials again when S3 says they've
      # expired: without it a connection kept them for good, and every panel and alert rule failed with
      # ExpiredToken once the first set ran out, until Grafana restarted. threads = 8: DuckDB starts one
      # thread a CPU, and the task has half of one, so it read the store's files one S3 request at a time,
      # about 30 ms each. The work is waiting on S3, not on the CPU, so eight read at once.
      { name = "USAGE_INIT", value = "SET threads = 8; SET autoinstall_known_extensions = false; SET extension_directory = '/opt/duckdb-extensions'; LOAD httpfs; LOAD aws; CREATE OR REPLACE SECRET usage_store (TYPE s3, PROVIDER credential_chain, REGION '${var.region}', REFRESH auto);" },
      # Grafana gives a plugin almost none of its own environment, so without this the DuckDB plugin never
      # sees the task role's credentials and the secret above fails to create: every panel and alert errors.
      # It forwards the whole environment to that one plugin, the two secrets included. The data source's
      # lock (queries/lock.sql) is what keeps them there: no file outside the store, no getenv, no unlock.
      # The cloud README's check 7 is the test.
      { name = "GF_PLUGINS_FORWARD_HOST_ENV_VARS", value = "motherduck-duckdb-datasource" },
      { name = "GF_SERVER_ROOT_URL", value = var.grafana_url },
      # Sign-in through the identity provider only: no login form, no basic auth on the API, and no
      # built-in admin account whose default password could still work.
      { name = "GF_AUTH_DISABLE_LOGIN_FORM", value = "true" },
      { name = "GF_AUTH_BASIC_ENABLED", value = "false" },
      { name = "GF_SECURITY_DISABLE_INITIAL_ADMIN_CREATION", value = "true" },
      { name = "GF_AUTH_ANONYMOUS_ENABLED", value = "false" },
      { name = "GF_AUTH_GENERIC_OAUTH_ENABLED", value = "true" },
      { name = "GF_AUTH_GENERIC_OAUTH_NAME", value = var.oauth.name },
      { name = "GF_AUTH_GENERIC_OAUTH_CLIENT_ID", value = var.oauth.client_id },
      { name = "GF_AUTH_GENERIC_OAUTH_AUTH_URL", value = var.oauth.auth_url },
      { name = "GF_AUTH_GENERIC_OAUTH_TOKEN_URL", value = var.oauth.token_url },
      { name = "GF_AUTH_GENERIC_OAUTH_API_URL", value = var.oauth.api_url },
      { name = "GF_AUTH_GENERIC_OAUTH_ALLOWED_DOMAINS", value = var.oauth.allowed_domains },
      { name = "GF_AUTH_GENERIC_OAUTH_SCOPES", value = "openid email profile" },
      { name = "GF_USERS_AUTO_ASSIGN_ORG_ROLE", value = "Viewer" },
    ]
    mountPoints = [{ sourceVolume = "grafana-data", containerPath = "/var/lib/grafana", readOnly = false }]
    secrets = concat([
      { name = "GF_AUTH_GENERIC_OAUTH_CLIENT_SECRET", valueFrom = var.oauth.client_secret_arn },
      { name = "USAGE_ALERT_WEBHOOK", valueFrom = var.alert_webhook_secret_arn },
      ], var.secret_key_secret_arn == null ? [] : [
      { name = "GF_SECURITY_SECRET_KEY", valueFrom = var.secret_key_secret_arn },
    ])
    logConfiguration = {
      logDriver = "awslogs"
      options = {
        awslogs-group         = aws_cloudwatch_log_group.grafana.name
        awslogs-region        = var.region
        awslogs-stream-prefix = "grafana"
      }
    }
  }])
}

resource "aws_security_group" "alb" {
  name   = "${var.name}-alb"
  vpc_id = var.vpc_id
  ingress {
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = var.allowed_cidrs
  }
  egress {
    from_port   = 3000
    to_port     = 3000
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }
}

resource "aws_security_group" "grafana" {
  name   = "${var.name}-grafana"
  vpc_id = var.vpc_id
  ingress {
    from_port       = 3000
    to_port         = 3000
    protocol        = "tcp"
    security_groups = [aws_security_group.alb.id]
  }
  egress {
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }
  egress {
    from_port       = 2049
    to_port         = 2049
    protocol        = "tcp"
    security_groups = [aws_security_group.grafana_efs.id]
  }
}

resource "aws_lb" "grafana" {
  name                       = "${var.name}-grafana"
  load_balancer_type         = "application"
  subnets                    = var.public_subnet_ids
  security_groups            = [aws_security_group.alb.id]
  drop_invalid_header_fields = true
}

resource "aws_lb_target_group" "grafana" {
  name        = "${var.name}-grafana"
  port        = 3000
  protocol    = "HTTP"
  target_type = "ip"
  vpc_id      = var.vpc_id
  # The old task stops before the new one starts (see the service), so its drain is the outage: keep it short.
  deregistration_delay = 15
  health_check {
    path = "/api/health"
  }
}

resource "aws_lb_listener" "grafana" {
  load_balancer_arn = aws_lb.grafana.arn
  port              = 443
  protocol          = "HTTPS"
  ssl_policy        = "ELBSecurityPolicy-TLS13-1-2-2021-06"
  certificate_arn   = var.certificate_arn
  default_action {
    type             = "forward"
    target_group_arn = aws_lb_target_group.grafana.arn
  }
}

resource "aws_ecs_service" "grafana" {
  name            = "${var.name}-grafana"
  cluster         = aws_ecs_cluster.usage.id
  task_definition = aws_ecs_task_definition.grafana.arn
  desired_count   = 1
  launch_type     = "FARGATE"
  # Stop the old task before starting the new one. Two Grafanas at once would each send the same alert, and
  # would both write the one SQLite database on EFS. The cost is a minute or two without Grafana per deploy.
  deployment_minimum_healthy_percent = 0
  deployment_maximum_percent         = 100
  # ECS turns this on for new services, and it refuses a maximum of 100%. One task has nothing to rebalance.
  availability_zone_rebalancing = "DISABLED"
  # Grafana's first start on an empty database runs its migrations over NFS, which took over two minutes, and
  # the load balancer's checks stopped that task before it answered. Later starts are faster.
  health_check_grace_period_seconds = 300
  # With grafana_public_ip the task sits in the public subnets with an address of its own and reaches sign-in
  # and DuckDB's extensions through the internet gateway, so the network needs no NAT. Its security group
  # still takes traffic only from the load balancer.
  network_configuration {
    subnets          = local.grafana_subnets
    security_groups  = [aws_security_group.grafana.id]
    assign_public_ip = var.grafana_public_ip
  }
  load_balancer {
    target_group_arn = aws_lb_target_group.grafana.arn
    container_name   = "grafana"
    container_port   = 3000
  }
  depends_on = [aws_lb_listener.grafana]
}
