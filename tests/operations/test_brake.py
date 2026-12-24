from operations.brake import close_api, message, pause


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


class FakeGateway:
    def __init__(self, disabled):
        self.disabled = disabled
        self.updates = []

    def get_api(self, ApiId):
        return {"ApiId": ApiId, "DisableExecuteApiEndpoint": self.disabled}

    def update_api(self, **arguments):
        self.updates.append(arguments)


def test_the_api_is_closed_once():
    gateway = FakeGateway(disabled=False)
    assert close_api(gateway, "abc")
    assert gateway.updates == [{"ApiId": "abc", "DisableExecuteApiEndpoint": True}]
    assert not close_api(FakeGateway(disabled=True), "abc")


def test_the_email_says_only_what_happened():
    text = message(schedule_paused=False, api_closed=True, from_alarm=True)
    assert "too many requests" in text and "API is closed" in text
    assert "daily run" not in text
