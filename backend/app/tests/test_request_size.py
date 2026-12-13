import asyncio

from app.middleware.request_size import RequestBodyLimitMiddleware


def run_asgi(middleware, body_chunks):
    sent_messages = []
    received_body = []

    messages = [
        {
            "type": "http.request",
            "body": chunk,
            "more_body": index < len(body_chunks) - 1,
        }
        for index, chunk in enumerate(body_chunks)
    ]

    message_index = 0

    async def receive():
        nonlocal message_index

        if message_index < len(messages):
            message = messages[message_index]
            message_index += 1
            return message

        return {"type": "http.disconnect"}

    async def send(message):
        sent_messages.append(message)

    async def downstream(scope, receive, send):
        while True:
            message = await receive()

            if message["type"] == "http.disconnect":
                break

            received_body.append(message.get("body", b""))

            if not message.get("more_body", False):
                break

        await send(
            {
                "type": "http.response.start",
                "status": 200,
                "headers": [],
            }
        )
        await send(
            {
                "type": "http.response.body",
                "body": b"OK",
                "more_body": False,
            }
        )

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": "/test",
        "raw_path": b"/test",
        "query_string": b"",
        "headers": [],
        "server": ("test", 80),
        "client": ("127.0.0.1", 12345),
    }

    middleware_app = RequestBodyLimitMiddleware(
        downstream,
        max_body_bytes=10,
    )

    asyncio.run(
        middleware_app(scope, receive, send)
    )

    return sent_messages, received_body


def test_request_without_content_length_under_limit_is_allowed():
    sent, received = run_asgi(
        None,
        [b"1234", b"56789"],
    )

    assert sent[0]["status"] == 200
    assert b"".join(received) == b"123456789"


def test_request_without_content_length_over_limit_is_rejected():
    sent, received = run_asgi(
        None,
        [b"123456", b"78901"],
    )

    assert sent[0]["status"] == 413
    assert b"".join(received) == b""

    assert sent[1]["body"] == (
        b'{"detail": "Request body is too large."}'
    )
