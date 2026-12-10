"""RecordingCallback prints exactly what the official NamedCallback prints, and counts it."""

from pydantic_ai import Agent

from agent_utils import NamedCallback
from hw2_evidence import RecordingCallback
from iams.scripted import scripted_model, text, tool, tool_returns


def make_agent():
    def policy(messages, info):
        if len(tool_returns(messages, "ping")) < 2:
            return [tool("ping", n=len(tool_returns(messages, "ping")))]
        return [text("MOCK done")]

    agent = Agent(scripted_model(policy, "callback"), name="mock_agent")

    @agent.tool_plain
    def ping(n: int) -> str:
        return f"MOCK pong {n}"

    return agent


async def run_with(callback_cls, capsys):
    agent = make_agent()
    callback = callback_cls(agent)
    await agent.run("MOCK", event_stream_handler=callback)
    return callback, capsys.readouterr().out


async def test_same_output_as_named_callback(capsys):
    _, official = await run_with(NamedCallback, capsys)
    recording, ours = await run_with(RecordingCallback, capsys)
    assert ours == official and official.count("TOOL CALL") == 2
    assert recording.count == 2 and recording.names() == ["ping", "ping"]
    assert recording.calls[1]["args"] == {"n": 1}
