"""Keeps the model's own text, which the agents parse and then drop."""

from linkfall.supervisor.modelclient import ModelClient, ModelRequest, ModelResponse


class RecordingClient:
    def __init__(self, inner: ModelClient) -> None:
        self._inner = inner
        self._last: ModelResponse | None = None

    async def complete(self, request: ModelRequest) -> ModelResponse:
        response = await self._inner.complete(request)
        self._last = response
        return response

    @property
    def answered(self) -> bool:
        """True when a response is waiting to be taken."""
        return self._last is not None

    def take(self) -> ModelResponse | None:
        """The response since the last take, or None if the call never returned."""
        response, self._last = self._last, None
        return response
