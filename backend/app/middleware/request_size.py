import json

from typing import Any, Awaitable, Callable


ASGIApp = Callable[..., Awaitable[None]]


class RequestBodyLimitMiddleware:
    """
    Membatasi ukuran keseluruhan HTTP request body.

    Membaca body secara bertahap sebelum meneruskannya ke aplikasi.
    Berlaku juga untuk request tanpa Content-Length.
    """

    def __init__(
        self,
        app: ASGIApp,
        max_body_bytes: int,
    ) -> None:
        self.app = app
        self.max_body_bytes = max_body_bytes

    async def __call__(
        self,
        scope: dict[str, Any],
        receive: Callable,
        send: Callable,
    ) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        messages: list[dict[str, Any]] = []
        total_size = 0

        while True:
            message = await receive()

            if message["type"] == "http.disconnect":
                messages.append(message)
                break

            if message["type"] != "http.request":
                continue

            body = message.get("body", b"")
            total_size += len(body)

            if total_size > self.max_body_bytes:
                response_body = json.dumps(
                    {"detail": "Request body is too large."}
                ).encode("utf-8")

                await send(
                    {
                        "type": "http.response.start",
                        "status": 413,
                        "headers": [
                            (b"content-type", b"application/json"),
                            (
                                b"content-length",
                                str(len(response_body)).encode("ascii"),
                            ),
                        ],
                    }
                )

                await send(
                    {
                        "type": "http.response.body",
                        "body": response_body,
                        "more_body": False,
                    }
                )
                return

            messages.append(message)

            if not message.get("more_body", False):
                break

        message_index = 0

        async def replay_receive() -> dict[str, Any]:
            nonlocal message_index

            if message_index < len(messages):
                message = messages[message_index]
                message_index += 1
                return message

            return {
                "type": "http.request",
                "body": b"",
                "more_body": False,
            }

        await self.app(scope, replay_receive, send)
