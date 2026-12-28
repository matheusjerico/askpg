"""A model that replies from a script, so that the exercises run without tokens."""
from google.adk.models import BaseLlm, LlmResponse
from google.genai import types


class Scripted(BaseLlm):
    model: str = "scripted"
    replies: list            # a string is an answer, a (name, args) pair is a request for a tool

    async def generate_content_async(self, llm_request, stream=False):
        reply = self.replies.pop(0)
        part = types.Part(text=reply) if isinstance(reply, str) else types.Part(
            function_call=types.FunctionCall(name=reply[0], args=reply[1]))
        yield LlmResponse(content=types.Content(role="model", parts=[part]))
