"""Spend brake. It deletes nothing.

AWS Budgets calls it at 80% of the budget: it pauses the daily run and closes the API.
The traffic alarm calls it when the API gets too many requests: it only closes the API.
"""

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


def close_api(gateway, api_id: str) -> bool:
    """Turn off the public address of the API. Return False if it already was."""
    if gateway.get_api(ApiId=api_id).get("DisableExecuteApiEndpoint"):
        return False
    gateway.update_api(ApiId=api_id, DisableExecuteApiEndpoint=True)
    return True


def message(schedule_paused: bool, api_closed: bool, from_alarm: bool) -> str:
    why = (
        "The API received too many requests."
        if from_alarm
        else "The account passed 80% of the monthly budget."
    )
    done = [
        text
        for text, happened in (
            ("The daily run is paused.", schedule_paused),
            ("The API is closed.", api_closed),
        )
        if happened
    ]
    return " ".join([why, *done, "Nothing was deleted. Review the spend before turning it on again."])


def lambda_handler(event, context):
    import boto3  # provided by the Lambda runtime

    from_alarm = event.get("source") == "aws.cloudwatch"
    paused = False if from_alarm else pause(boto3.client("scheduler"), os.environ["SCHEDULE_NAME"])
    api_closed = close_api(boto3.client("apigatewayv2"), os.environ["API_ID"])
    print(json.dumps({"from_alarm": from_alarm, "schedule_paused_now": paused, "api_closed_now": api_closed}))
    if paused or api_closed:
        boto3.client("sns").publish(
            TopicArn=os.environ["ALERTS_TOPIC"],
            Subject="Spend brake used",
            Message=message(paused, api_closed, from_alarm),
        )
    return {"schedule_paused_now": paused, "api_closed_now": api_closed}
