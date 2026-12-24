# The budget covers the whole account, so spend from other projects counts too.
# It notifies by email. At 80% it also calls the spend brake (operations.tf).
resource "aws_budgets_budget" "monthly" {
  name         = "${var.project}-monthly"
  budget_type  = "COST"
  time_unit    = "MONTHLY"
  limit_amount = tostring(var.budget_limit_usd)
  limit_unit   = "USD"

  dynamic "notification" {
    for_each = [50, 80, 100]

    content {
      notification_type          = "ACTUAL"
      comparison_operator        = "GREATER_THAN"
      threshold                  = notification.value
      threshold_type             = "PERCENTAGE"
      subscriber_email_addresses = [var.alert_email]
      subscriber_sns_topic_arns  = notification.value == 80 ? [aws_sns_topic.brake.arn] : []
    }
  }

  depends_on = [aws_sns_topic_policy.brake]
}
