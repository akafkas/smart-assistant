"""A scripted model, so the real agent and tool execution run without OpenAI."""
import json
import re

from agents.items import ModelResponse
from agents.models.interface import Model
from agents.usage import Usage
from openai.types.responses import (
    Response,
    ResponseCompletedEvent,
    ResponseFunctionToolCall,
    ResponseOutputMessage,
    ResponseOutputText,
    ResponseTextDeltaEvent,
)


def tool_call(name: str, **args) -> ResponseFunctionToolCall:
    """Build a model output item that calls a tool with the given arguments."""
    return ResponseFunctionToolCall(
        name=name, arguments=json.dumps(args), call_id="call", type="function_call")


def answer(text: str) -> ResponseOutputMessage:
    """Build a model output item that contains text."""
    return ResponseOutputMessage(
        id="msg", type="message", role="assistant", status="completed",
        content=[ResponseOutputText(text=text, type="output_text", annotations=[])])


class FakeModel(Model):
    """Returns one list of output items per model turn; an exception is raised instead.

    When streaming, text arrives word by word, and an exception inside a turn is
    raised after the items before it.
    """

    def __init__(self, *turns):
        """Prepare the turns. The inputs the model receives are collected in .inputs."""
        self.turns = list(turns)
        self.inputs = []

    async def get_response(self, system_instructions, input, *args, **kwargs):
        """Return the next turn in one piece. Called by the SDK's Runner.run()."""
        self.inputs.append(input)
        turn = self.turns.pop(0)
        if isinstance(turn, Exception):
            raise turn
        return ModelResponse(output=turn, usage=Usage(requests=1, output_tokens=9), response_id=None)

    async def stream_response(self, system_instructions, input, *args, **kwargs):
        """Yield the next turn word by word. Called by the SDK's Runner.run_streamed()."""
        self.inputs.append(input)
        turn = self.turns.pop(0)
        for item in [turn] if isinstance(turn, Exception) else turn:
            if isinstance(item, Exception):
                raise item
            if isinstance(item, ResponseOutputMessage):
                for word in re.findall(r"\s*\S+|\s+$", item.content[0].text):
                    yield ResponseTextDeltaEvent.model_construct(
                        type="response.output_text.delta", delta=word)
        yield ResponseCompletedEvent.model_construct(
            type="response.completed",
            response=Response.model_construct(
                id="response", output=turn,
                usage=Usage(requests=1, output_tokens=9)))
