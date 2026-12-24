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
from app.startup import OUTSIDE_KEYS, StartupError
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
            "DEMAND_CODE_KEY": "another-long-random-value",
            "APP_ENV": "",
            "FLASK_ENV": "",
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
        ENVIRONMENT = "production"
        SECRET_KEY = key

    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        create_app(ProductionConfig)


@pytest.mark.parametrize(
    ("key", "message"),
    (
        (None, "Set DEMAND_CODE_KEY"),
        ("dev-only-demand-code-key", "Set DEMAND_CODE_KEY"),
        ("replace-with-another-secret", "Set DEMAND_CODE_KEY"),
        ("a-long-random-value", "must be different"),
    ),
)
def test_production_needs_its_own_demand_code_key(key, message):
    class ProductionConfig(MockProviderConfig):
        ENVIRONMENT = "production"
        SECRET_KEY = "a-long-random-value"
        DEMAND_CODE_KEY = key

    with pytest.raises(RuntimeError, match=message):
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


@pytest.mark.parametrize(
    ("environment", "message"),
    (
        ({"APP_ENV": "staging"}, "Set APP_ENV to one of"),
        ({"FLASK_ENV": "staging"}, "Set APP_ENV to one of"),
        (
            {"APP_ENV": "demo", "FLASK_ENV": "production"},
            "APP_ENV and FLASK_ENV disagree",
        ),
    ),
)
def test_app_stops_in_an_unclear_environment(environment, message):
    result = start_app(SECRET_KEY="a-long-random-value", **environment)

    assert result.returncode == 3
    assert message in result.stderr


@pytest.mark.parametrize("name", OUTSIDE_KEYS)
def test_demo_does_not_start_with_an_outside_key(name):
    class DemoConfig(MockProviderConfig):
        ENVIRONMENT = "demo"

    setattr(DemoConfig, name, "outside-key-value")

    with pytest.raises(StartupError, match=name) as error:
        create_app(DemoConfig)

    assert "outside-key-value" not in str(error.value)


def test_demo_does_not_start_with_outside_providers():
    class DemoConfig(OpenAIProviderConfig):
        ENVIRONMENT = "demo"
        OPENAI_API_KEY = None

    with pytest.raises(StartupError, match="ASSISTANT_PROVIDER=fake"):
        create_app(DemoConfig)


def test_demo_needs_its_own_secret_key():
    class DemoConfig(MockProviderConfig):
        ENVIRONMENT = "demo"
        SECRET_KEY = "replace-with-a-secure-secret"

    with pytest.raises(StartupError, match="SECRET_KEY"):
        create_app(DemoConfig)


def test_old_database_addresses_are_accepted():
    address = TEST_DATABASE_URL.replace("postgresql://", "postgres://")

    assert start_app(DATABASE_URL=address).returncode == 0
