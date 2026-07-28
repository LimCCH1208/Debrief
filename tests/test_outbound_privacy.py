from __future__ import annotations

from debrief.core.outbound_privacy import (
    CURRENT_REMOTE_DATA_CONSENT_VERSION,
    consent_is_current,
    redact_model_text,
    remote_data_scope,
    sanitize_model_messages,
)


class _Config:
    def __init__(self, values: dict):
        self._values = values

    def get(self, key: str, default=None):
        return self._values.get(key, default)


def test_remote_data_consent_is_bound_to_the_exact_endpoint() -> None:
    api_base = "https://relay.example.com/v1"
    config = _Config({
        "provider": "relay",
        "api_base": api_base,
        "remote_data_consent_version": CURRENT_REMOTE_DATA_CONSENT_VERSION,
        "remote_data_consent_scope": remote_data_scope("relay", api_base),
    })

    assert consent_is_current(config)
    config._values["api_base"] = "https://other.example.com/v1"
    assert not consent_is_current(config)


def test_remote_data_scope_treats_a_resource_url_as_its_api_base() -> None:
    assert remote_data_scope(
        "relay",
        "https://relay.example.com/v1/chat/completions",
    ) == remote_data_scope("relay", "https://relay.example.com/v1")


def test_remote_data_consent_fails_closed_when_fields_are_missing() -> None:
    config = _Config({
        "provider": "relay",
        "api_base": "https://relay.example.com/v1",
    })

    assert not consent_is_current(config)


def test_redact_model_text_covers_common_secret_and_identity_shapes() -> None:
    github_token = "ghp_" + "abcdefghijklmnopqrstuvwxyz1234567890"
    private_key = (
        "-----BEGIN " + "PRIVATE KEY-----\nprivate-material\n"
        "-----END " + "PRIVATE KEY-----"
    )
    jwt = "eyJheaderheader.payloadpayload.signaturevalue"
    stripe_token = "sk_" + "live_abcdefghijklmnopqrstuvwx"
    groq_token = "gsk_" + "abcdefghijklmnopqrstuvwxyz123456"
    xai_token = "xai-" + "abcdefghijklmnopqrstuvwxyz123456"
    custom_token = "custom-token-value-123456"
    framework_secret = "django-framework-secret-value"
    webhook_secret = "webhook-signing-secret-value"
    source = (
        "Authorization: Bearer bearer-secret-token\n"
        "api_key=sk-proj-abcdefghijklmnop\n"
        "password='correct-horse-battery'\n"
        f"github={github_token}\n"
        f"{private_key}\n"
        "DATABASE_URL=postgresql://db-user:db-password@db.example.com/app\n"
        f"session={jwt}\n"
        f"stripe={stripe_token}\n"
        f"GROQ_API_KEY={groq_token}\n"
        f'XAI_API_KEY="{xai_token}"\n'
        f"CUSTOM_REPLAY_TOKEN={custom_token}\n"
        f'SECRET_KEY="{framework_secret}"\n'
        f"DJANGO_SECRET_KEY='{framework_secret}'\n"
        f"PAYMENT_WEBHOOK_SECRET={webhook_secret}\n"
        "AWS_SECRET_ACCESS_KEY=wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY\n"
        "paths=/Users/alice/work/app.py C:\\Users\\bob\\work\\app.py"
    )

    redacted, report = redact_model_text(source)

    assert report.total >= 13
    assert "bearer-secret-token" not in redacted
    assert "sk-proj-abcdefghijklmnop" not in redacted
    assert "correct-horse-battery" not in redacted
    assert "private-material" not in redacted
    assert "db-password" not in redacted
    assert "db.example.com/app" in redacted
    assert jwt not in redacted
    assert stripe_token not in redacted
    assert groq_token not in redacted
    assert xai_token not in redacted
    assert custom_token not in redacted
    assert framework_secret not in redacted
    assert webhook_secret not in redacted
    assert "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY" not in redacted
    assert "/Users/alice" not in redacted
    assert "C:\\Users\\bob" not in redacted
    assert "~" in redacted


def test_redact_model_text_covers_quoted_and_header_credentials() -> None:
    source = (
        'password: "correct horse battery staple"\n'
        '"client_secret": "secret value with spaces"\n'
        "//registry.npmjs.org/:_authToken=legacy-token-value-123456\n"
        "Authorization: Basic dXNlcjpwYXNzd29yZA=="
    )

    redacted, report = redact_model_text(source)

    assert report.total == 4
    assert "correct horse battery staple" not in redacted
    assert "secret value with spaces" not in redacted
    assert "legacy-token-value-123456" not in redacted
    assert "dXNlcjpwYXNzd29yZA==" not in redacted
    assert redacted.count("<redacted:secret>") == 3
    assert "<redacted:authorization-token>" in redacted


def test_sanitize_model_messages_preserves_code_and_does_not_mutate_input() -> None:
    messages = [{
        "role": "user",
        "content": "async def build_route():\n    token = 'sk-abcdefghijklmnop'\n    return 1",
    }]

    sanitized, report = sanitize_model_messages(messages)

    assert report.total == 1
    assert "async def build_route" in sanitized[0]["content"]
    assert "<redacted:api-key>" in sanitized[0]["content"]
    assert "sk-abcdefghijklmnop" in messages[0]["content"]
    assert sanitized is not messages
    assert sanitized[0] is not messages[0]


def test_sanitize_model_messages_recurses_into_structured_content() -> None:
    api_key = "sk-" + "live-value-is-not-a-real-key"
    messages = [{
        "role": "user",
        "content": [
            {
                "type": "text",
                "text": "connect postgresql://student:private-pass@db.example.com/course",
            },
            {"type": "text", "text": f"token {api_key}"},
        ],
    }]

    sanitized, report = sanitize_model_messages(messages)

    content = sanitized[0]["content"]
    assert report.total == 2
    assert "private-pass" not in content[0]["text"]
    assert "db.example.com/course" in content[0]["text"]
    assert api_key not in content[1]["text"]
    assert "private-pass" in messages[0]["content"][0]["text"]


def test_sanitize_model_messages_recurses_into_tool_metadata() -> None:
    api_key = "sk-" + "tool-call-secret-value"
    messages = [{
        "role": "assistant",
        "content": "准备调用工具",
        "function_call": {
            "name": "inspect_project",
            "arguments": f'{{"api_key":"{api_key}"}}',
        },
        "tool_calls": [{
            "id": "call_1",
            "type": "function",
            "function": {
                "name": "inspect_project",
                "arguments": (
                    '{"database":"postgresql://student:private-pass@'
                    'db.example.com/course"}'
                ),
            },
        }],
    }]

    sanitized, report = sanitize_model_messages(messages)

    assert report.total == 2
    assert api_key not in sanitized[0]["function_call"]["arguments"]
    assert "private-pass" not in (
        sanitized[0]["tool_calls"][0]["function"]["arguments"]
    )
    assert "db.example.com/course" in (
        sanitized[0]["tool_calls"][0]["function"]["arguments"]
    )
    assert api_key in messages[0]["function_call"]["arguments"]
    assert sanitized[0]["tool_calls"] is not messages[0]["tool_calls"]
