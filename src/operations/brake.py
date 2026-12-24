"""Spend brake: AWS Budgets calls this at 80% of the budget. It pauses the schedule and deletes nothing."""

import json
import os

# What update_schedule accepts. It replaces the whole schedule, so everything must be sent back.
FIELDS = (
    "ActionAfterCompletion",
    "Description",
    "EndDate",
    "FlexibleTimeWindow",
    "GroupName",
    "KmsKeyArn",
    "Name",
    "ScheduleExpression",
    "ScheduleExpressionTimezone",
    "StartDate",
    "Target",
)


def pause(scheduler, name: str) -> bool:
    """Disable the schedule. Return False if it already was."""
    schedule = scheduler.get_schedule(Name=name)
    if schedule["State"] == "DISABLED":
        return False
    scheduler.update_schedule(**{f: schedule[f] for f in FIELDS if f in schedule}, State="DISABLED")
    return True


def lambda_handler(event, context):
    import boto3  # provided by the Lambda runtime

    name = os.environ["SCHEDULE_NAME"]
    paused = pause(boto3.client("scheduler"), name)
    print(json.dumps({"schedule": name, "paused_now": paused}))
    if paused:
        boto3.client("sns").publish(
            TopicArn=os.environ["ALERTS_TOPIC"],
            Subject="Spend brake: daily run paused",
            Message=f"The account passed 80% of the monthly budget. The schedule {name} is now disabled. "
            "Nothing was deleted. Review the spend before enabling it again.",
        )
    return {"paused_now": paused}
