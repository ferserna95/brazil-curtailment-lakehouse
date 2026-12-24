from operations.brake import pause


class FakeScheduler:
    def __init__(self, state):
        self.schedule = {
            "Name": "daily",
            "GroupName": "default",
            "State": state,
            "ScheduleExpression": "cron(0 12 * * ? *)",
            "FlexibleTimeWindow": {"Mode": "OFF"},
            "Target": {"Arn": "arn", "RoleArn": "role"},
            "Arn": "read-only",
            "ResponseMetadata": {},
        }
        self.updates = []

    def get_schedule(self, Name):
        return self.schedule

    def update_schedule(self, **arguments):
        self.updates.append(arguments)


def test_pause_changes_only_the_state():
    scheduler = FakeScheduler("ENABLED")
    assert pause(scheduler, "daily")

    kept = {k: v for k, v in scheduler.schedule.items() if k not in ("Arn", "ResponseMetadata")}
    assert scheduler.updates == [kept | {"State": "DISABLED"}]


def test_a_second_alert_does_nothing():
    scheduler = FakeScheduler("DISABLED")
    assert not pause(scheduler, "daily")
    assert scheduler.updates == []
