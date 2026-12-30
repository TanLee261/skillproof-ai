import asyncio

from app.api_document_inputs import (
    MAX_MANUAL_REQUEST_BYTES,
    MAX_PDF_REQUEST_BYTES,
    DocumentInputBodyLimitMiddleware,
)


def _run(middleware_type, scope, receive, app_called):
    sent = []

    async def app(_scope, _receive, _send):
        app_called.append(True)
        await _receive()

    async def send(message):
        sent.append(message)

    asyncio.run(middleware_type(app)(scope, receive, send))
    return sent


def _scope(path, content_type, content_length=None):
    headers = [(b"content-type", content_type.encode())]
    if content_length is not None:
        headers.append((b"content-length", str(content_length).encode()))
    return {"type": "http", "method": "POST", "path": path, "headers": headers}


def test_content_length_over_limit_is_rejected_before_reading_body():
    received = []
    app_called = []

    async def receive():
        received.append(True)
        return {"type": "http.request", "body": b"", "more_body": False}

    sent = _run(
        DocumentInputBodyLimitMiddleware,
        _scope(
            "/api/v1/profiles/abc/documents/cv-pdf",
            "multipart/form-data; boundary=x",
            MAX_PDF_REQUEST_BYTES + 1,
        ),
        receive,
        app_called,
    )
    assert sent[0]["status"] == 413
    assert received == []
    assert app_called == []


def test_streamed_body_over_limit_is_rejected_even_without_content_length():
    app_called = []

    async def receive():
        return {
            "type": "http.request",
            "body": b"x" * (MAX_MANUAL_REQUEST_BYTES + 1),
            "more_body": False,
        }

    sent = _run(
        DocumentInputBodyLimitMiddleware,
        _scope(
            "/api/v1/profiles/abc/documents/manual",
            "application/json",
        ),
        receive,
        app_called,
    )
    assert sent[0]["status"] == 413
    assert app_called == [True]
