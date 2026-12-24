import os
import subprocess
import sys
from pathlib import Path

import pytest

from app import create_app
from app.providers.assistant.fake_provider import (
    FakeAssistantProvider,
)
from app.providers.assistant.fake_conversation_decision_provider import (
    FakeConversationDecisionProvider,
)
from app.providers.assistant.openai_provider import (
    OpenAIAssistantProvider,
)
from app.providers.assistant.openai_conversation_decision_provider import (
    OpenAIConversationDecisionProvider,
)
from app.providers.places.mock_provider import MockPlacesProvider
from app.repositories.in_memory_search_session import (
    InMemorySearchSessionRepository,
)
from app.services.conversation_manager import ConversationManager
from app.services.conversation_orchestrator import (
    ConversationOrchestrator,
)
from tests.conftest import TEST_DATABASE_URL, TestConfig


class MockProviderConfig(TestConfig):
    ASSISTANT_PROVIDER = "fake"
    PLACES_PROVIDER = "mock"
    PLACES_API_KEY = None
    PLACES_REQUEST_TIMEOUT_SECONDS = 10


class OpenAIProviderConfig(TestConfig):
    ASSISTANT_PROVIDER = "openai"
    OPENAI_API_KEY = "test-openai-key"
    ASSISTANT_MODEL = "test-model"
    PLACES_PROVIDER = "mock"
    PLACES_API_KEY = None
    PLACES_REQUEST_TIMEOUT_SECONDS = 10


def test_create_app_registers_configured_places_provider():
    app = create_app(MockProviderConfig)

    assert isinstance(
        app.extensions["places_provider"],
        MockPlacesProvider,
    )


def test_create_app_registers_configured_assistant_provider():
    app = create_app(MockProviderConfig)

    assert isinstance(
        app.extensions["assistant_provider"],
        FakeAssistantProvider,
    )


def test_create_app_registers_openai_assistant_provider():
    app = create_app(OpenAIProviderConfig)

    provider = app.extensions["assistant_provider"]

    assert isinstance(
        provider,
        OpenAIAssistantProvider,
    )

    assert provider.model == "test-model"


def test_create_app_registers_search_session_repository():
    app = create_app(MockProviderConfig)

    assert isinstance(
        app.extensions["search_session_repository"],
        InMemorySearchSessionRepository,
    )


def test_create_app_registers_conversation_manager():
    app = create_app(MockProviderConfig)

    assert isinstance(
        app.extensions["conversation_manager"],
        ConversationManager,
    )


def test_app_registers_conversation_decision_provider(app):
    provider = app.extensions[
        "conversation_decision_provider"
    ]

    assert isinstance(
        provider,
        FakeConversationDecisionProvider,
    )


def test_app_registers_conversation_orchestrator(app):
    orchestrator = app.extensions[
        "conversation_orchestrator"
    ]

    assert isinstance(
        orchestrator,
        ConversationOrchestrator,
    )

    assert (
        orchestrator.decision_provider
        is app.extensions[
            "conversation_decision_provider"
        ]
    )


def test_app_registers_openai_conversation_decision_provider():
    class OpenAIConfig(TestConfig):
        ASSISTANT_PROVIDER = "openai"
        OPENAI_API_KEY = "test-openai-key"
        ASSISTANT_MODEL = "test-model"

    app = create_app(OpenAIConfig)

    provider = app.extensions[
        "conversation_decision_provider"
    ]

    assert isinstance(
        provider,
        OpenAIConversationDecisionProvider,
    )
    assert provider.model == "test-model"


def start_app(**environment):
    """Load the app the way the server does."""

    return subprocess.run(
        [sys.executable, "-c", "import run"],
        cwd=Path(__file__).parents[1],
        env={
            **os.environ,
            "DATABASE_URL": TEST_DATABASE_URL,
            "PLACES_PROVIDER": "mock",
            "ASSISTANT_PROVIDER": "fake",
            **environment,
        },
        capture_output=True,
        text=True,
    )


@pytest.mark.parametrize(
    "key",
    (
        None,
        "",
        "  ",
        "dev-only-change-before-production",
        "replace-with-a-secure-secret",
    ),
)
def test_production_does_not_start_with_an_unsafe_secret_key(key):
    class ProductionConfig(MockProviderConfig):
        IS_PRODUCTION = True
        SECRET_KEY = key

    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        create_app(ProductionConfig)


@pytest.mark.parametrize(
    ("environment", "key", "starts"),
    (
        ("production", "", False),
        ("Production", "a-long-random-value", True),
        ("development", "", True),
    ),
)
def test_flask_env_decides_whether_a_secret_key_is_needed(
    environment,
    key,
    starts,
):
    result = start_app(FLASK_ENV=environment, SECRET_KEY=key)

    assert (result.returncode == 0) is starts, result.stderr


@pytest.mark.parametrize(
    ("address", "message"),
    (
        ("", "DATABASE_URL is not set"),
        ("sqlite:///cityguide.db", "must be a PostgreSQL address"),
    ),
)
def test_app_stops_without_a_postgresql_address(address, message):
    result = start_app(DATABASE_URL=address)

    # Gunicorn retries forever unless the code is 3.
    assert result.returncode == 3
    assert message in result.stderr
    assert "Traceback" not in result.stderr


def test_old_database_addresses_are_accepted():
    address = TEST_DATABASE_URL.replace("postgresql://", "postgres://")

    assert start_app(DATABASE_URL=address).returncode == 0
