import pytest
from agents import Runner, set_tracing_disabled

from tests.fake_model import FakeModel, answer, tool_call
from vector_backend.agent import agent as agent_module

set_tracing_disabled(True)


class FakeSMTP:
    """Records what would be sent to a mail server, in .log."""

    log = []

    def __init__(self, host, port):
        """Record the connection."""
        self.log.append(("connect", host, port))

    def __enter__(self):
        """Support the with statement."""
        return self

    def __exit__(self, *args):
        """Nothing to close."""

    def starttls(self):
        """Record that encryption was turned on."""
        self.log.append(("starttls",))

    def login(self, user, password):
        """Record the credentials."""
        self.log.append(("login", user, password))

    def send_message(self, message):
        """Record the sender, recipient, subject, and text."""
        self.log.append(("send", message["From"], message["To"], message["Subject"],
                         message.get_content().strip()))


async def run_tool(monkeypatch, **config) -> str:
    """Helper: let the agent call send_email with this configuration; return the tool's output."""
    monkeypatch.setattr(FakeSMTP, "log", [])
    monkeypatch.setattr(agent_module.smtplib, "SMTP", FakeSMTP)
    for name in ("SMTP_HOST", "SMTP_USER", "SMTP_PASS", "FROM_ADDR"):
        monkeypatch.setattr(agent_module, name, config.get(name))
    monkeypatch.setattr(agent_module, "SMTP_PORT", 2525)
    model = FakeModel(
        [tool_call("send_email", recipient="to@example.com", subject="Hi", body="Text")],
        [answer("done")])
    await Runner.run(agent_module.assistant.clone(model=model), "question")
    return next(i["output"] for i in model.inputs[1] if i.get("type") == "function_call_output")


@pytest.mark.asyncio
async def test_email_is_sent_over_tls(monkeypatch):
    output = await run_tool(monkeypatch, SMTP_HOST="mail", FROM_ADDR="from@example.com",
                            SMTP_USER="user", SMTP_PASS="pass")
    assert FakeSMTP.log == [
        ("connect", "mail", 2525), ("starttls",), ("login", "user", "pass"),
        ("send", "from@example.com", "to@example.com", "Hi", "Text")]
    assert output.startswith("Email sent to to@example.com")


@pytest.mark.asyncio
async def test_missing_configuration_is_reported_to_the_model(monkeypatch):
    assert "Email is not configured" in await run_tool(monkeypatch)
    assert FakeSMTP.log == []
