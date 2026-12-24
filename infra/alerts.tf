# Email for failures, late data and the spend brake. AWS sends a confirmation link first.
resource "aws_sns_topic" "alerts" {
  name = "${var.project}-alerts"
}

resource "aws_sns_topic_subscription" "alerts_email" {
  topic_arn = aws_sns_topic.alerts.arn
  protocol  = "email"
  endpoint  = var.alert_email
}

resource "aws_sns_topic_policy" "alerts" {
  arn = aws_sns_topic.alerts.arn
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Action    = "sns:Publish"
      Resource  = aws_sns_topic.alerts.arn
      Principal = { Service = ["events.amazonaws.com", "cloudwatch.amazonaws.com"] }
      Condition = { StringEquals = { "aws:SourceAccount" = data.aws_caller_identity.current.account_id } }
    }]
  })
}

resource "aws_cloudwatch_event_rule" "daily_failed" {
  name = "${var.project}-daily-failed"
  event_pattern = jsonencode({
    source      = ["aws.states"]
    detail-type = ["Step Functions Execution Status Change"]
    detail = {
      status          = ["FAILED", "TIMED_OUT", "ABORTED"]
      stateMachineArn = [aws_sfn_state_machine.daily.arn]
    }
  })
}

resource "aws_cloudwatch_event_target" "daily_failed" {
  rule = aws_cloudwatch_event_rule.daily_failed.name
  arn  = aws_sns_topic.alerts.arn

  input_transformer {
    input_paths = {
      status = "$.detail.status"
      error  = "$.detail.error"
      cause  = "$.detail.cause"
      name   = "$.detail.name"
    }
    input_template = "\"The daily run <name> ended as <status>. Error: <error>. Cause: <cause>\""
  }
}

# Catches what the rule cannot see: a schedule that never starts. Silent while the schedule is off.
resource "aws_cloudwatch_metric_alarm" "no_success" {
  alarm_name        = "${var.project}-no-successful-run"
  alarm_description = "No daily run has succeeded in two days."
  namespace         = "AWS/States"
  metric_name       = "ExecutionsSucceeded"
  dimensions        = { StateMachineArn = aws_sfn_state_machine.daily.arn }
  statistic         = "Sum"
  # Hourly steps: with daily ones, CloudWatch takes many hours to notice a recovery.
  period              = 3600
  evaluation_periods  = 48
  comparison_operator = "LessThanThreshold"
  threshold           = 1
  treat_missing_data  = "breaching"
  actions_enabled     = var.schedule_enabled
  alarm_actions       = [aws_sns_topic.alerts.arn]
}
