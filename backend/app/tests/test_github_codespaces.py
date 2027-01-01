from app.services import github_codespaces


def configure(monkeypatch):
    monkeypatch.setattr(
        github_codespaces.settings,
        "github_codespaces_token",
        "test-token",
    )
    monkeypatch.setattr(
        github_codespaces.settings,
        "github_codespace_name",
        "test-codespace",
    )


def test_not_configured(monkeypatch):
    monkeypatch.setattr(
        github_codespaces.settings,
        "github_codespaces_token",
        "",
    )
    monkeypatch.setattr(
        github_codespaces.settings,
        "github_codespace_name",
        "",
    )

    result = github_codespaces.recover_codespace()

    assert result["status"] == "not_configured"


def test_available_codespace_is_not_started(monkeypatch):
    configure(monkeypatch)
    calls = []

    def fake_request(method, path):
        calls.append((method, path))
        return 200, {"state": "Available"}

    monkeypatch.setattr(
        github_codespaces,
        "_github_request",
        fake_request,
    )

    result = github_codespaces.recover_codespace()

    assert result["status"] == "active"
    assert len(calls) == 1
    assert calls[0][0] == "GET"


def test_shutdown_codespace_is_started(monkeypatch):
    configure(monkeypatch)
    calls = []

    def fake_request(method, path):
        calls.append((method, path))
        if method == "GET":
            return 200, {"state": "Shutdown"}
        return 202, {}

    monkeypatch.setattr(
        github_codespaces,
        "_github_request",
        fake_request,
    )

    result = github_codespaces.recover_codespace()

    assert result["status"] == "starting"
    assert calls == [
        ("GET", "/user/codespaces/test-codespace"),
        ("POST", "/user/codespaces/test-codespace/start"),
    ]


def test_starting_codespace_is_not_started_again(monkeypatch):
    configure(monkeypatch)
    calls = []

    def fake_request(method, path):
        calls.append(method)
        return 200, {"state": "Starting"}

    monkeypatch.setattr(
        github_codespaces,
        "_github_request",
        fake_request,
    )

    result = github_codespaces.recover_codespace()

    assert result["status"] == "starting"
    assert calls == ["GET"]


def test_permission_error_is_reported(monkeypatch):
    configure(monkeypatch)

    def fake_request(method, path):
        raise RuntimeError(
            "GitHub API menolak permintaan (HTTP 403)."
        )

    monkeypatch.setattr(
        github_codespaces,
        "_github_request",
        fake_request,
    )

    result = github_codespaces.recover_codespace()

    assert result["status"] == "error"
    assert result["reason"] == "github_permission_denied"
    assert "test-token" not in result["message"]
