from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from xaa.api.app import create_app
from xaa.providers.lm_studio import LMStudioProvider, ModelInfo, ProviderError
from xaa.providers.openai_compatible import (
    OpenAICompatibleProvider,
    ProviderAuthenticationError,
)
from xaa.providers.router import OPENAI_MODEL_PREFIX, ProviderRouter
from xaa.storage.runs import RunStore

TOKEN = "provider-settings-test-token-long-enough-for-validation"


class AvailableProvider(LMStudioProvider):
    async def health(self) -> bool:
        return True

    async def models(self) -> list[ModelInfo]:
        return [ModelInfo(id="fixture/model")]

    async def stream(self, *, model: str, messages: list[dict[str, Any]]) -> AsyncIterator[str]:
        yield "{}"

    async def close(self) -> None:
        return None


class MemoryCredentialStore:
    def __init__(self) -> None:
        self.value: str | None = None

    def get(self, profile: str = "lm-studio") -> str | None:
        return self.value

    def set(self, token: str, profile: str = "lm-studio") -> None:
        self.value = token

    def delete(self, profile: str = "lm-studio") -> None:
        self.value = None


class FixtureCompatibleProvider(OpenAICompatibleProvider):
    def __init__(self) -> None:
        super().__init__("https://compatible.example.test")

    async def models(self) -> list[ModelInfo]:
        return [ModelInfo(id="remote/model")]

    async def health(self) -> bool:
        return True


class RejectingCompatibleProvider(FixtureCompatibleProvider):
    async def models(self) -> list[ModelInfo]:
        raise ProviderError("sensitive low-level provider response")


class AuthenticationRejectingCompatibleProvider(FixtureCompatibleProvider):
    async def models(self) -> list[ModelInfo]:
        raise ProviderAuthenticationError("sensitive provider authentication detail")


@pytest.mark.parametrize(
    "endpoint",
    [
        "http://127.0.0.1:1234",
        "http://localhost:1234/",
        "http://[::1]:1234",
        "http://127.0.0.2:9999",
    ],
)
def test_lm_studio_endpoint_accepts_loopback_addresses(endpoint: str) -> None:
    assert LMStudioProvider.validate_endpoint(endpoint).startswith("http://")


@pytest.mark.parametrize(
    "endpoint",
    [
        "https://127.0.0.1:1234",
        "http://8.8.8.8:1234",
        "http://user:password@127.0.0.1:1234",
        "http://127.0.0.1:1234/api",
        "http://127.0.0.1:1234/?redirect=1",
        "file:///tmp/model-server",
    ],
)
def test_lm_studio_endpoint_rejects_non_loopback_or_ambiguous_urls(endpoint: str) -> None:
    with pytest.raises(ValueError):
        LMStudioProvider.validate_endpoint(endpoint)


def test_authenticated_provider_settings_persist_endpoint_and_model(workspace_tmp_path):
    store = RunStore(workspace_tmp_path / "provider.sqlite3")
    provider = AvailableProvider()
    headers = {"Authorization": f"Bearer {TOKEN}"}
    with TestClient(create_app(provider, SecretStr(TOKEN), store=store)) as client:
        assert client.get("/providers/lm-studio/config").status_code == 401
        initial = client.get("/providers/lm-studio/config", headers=headers)
        assert initial.json() == {
            "endpoint": "http://127.0.0.1:1234",
            "selected_model": None,
        }
        refused = client.put(
            "/providers/lm-studio/config",
            headers=headers,
            json={"endpoint": "http://192.0.2.1:1234"},
        )
        assert refused.status_code == 422
        saved = client.put(
            "/providers/lm-studio/config",
            headers=headers,
            json={"endpoint": "http://localhost:8123"},
        )
        assert saved.status_code == 200
        assert saved.json() == {"endpoint": "http://127.0.0.1:8123", "selected_model": None}
        selected = client.put(
            "/providers/lm-studio/selection",
            headers=headers,
            json={"model": "fixture/model"},
        )
        assert selected.status_code == 200
        assert client.get("/providers/lm-studio/config", headers=headers).json() == {
            "endpoint": "http://127.0.0.1:8123",
            "selected_model": "fixture/model",
        }
        assert (
            client.put(
                "/providers/lm-studio/selection",
                headers=headers,
                json={"model": "missing/model"},
            ).status_code
            == 422
        )


def test_provider_endpoint_cannot_change_while_worker_owns_a_run(workspace_tmp_path):
    store = RunStore(workspace_tmp_path / "provider-active.sqlite3")
    run = store.create_run(
        objective="Active", acceptance_criteria=[], workspace=None, mode="observe", model=None
    )
    assert store.acquire_lease(run["id"], "worker")
    headers = {"Authorization": f"Bearer {TOKEN}"}
    with TestClient(create_app(AvailableProvider(), SecretStr(TOKEN), store=store)) as client:
        response = client.put(
            "/providers/lm-studio/config",
            headers=headers,
            json={"endpoint": "http://localhost:8123"},
        )
    assert response.status_code == 409
    assert store.get_run(run["id"])["lease_owner"] is not None


def test_provider_configuration_put_allows_browser_preflight(workspace_tmp_path):
    with TestClient(
        create_app(
            AvailableProvider(),
            SecretStr(TOKEN),
            store=RunStore(workspace_tmp_path / "cors.sqlite3"),
        )
    ) as client:
        response = client.options(
            "/providers/lm-studio/config",
            headers={
                "Origin": "http://tauri.localhost",
                "Access-Control-Request-Method": "PUT",
                "Access-Control-Request-Headers": "authorization,content-type,idempotency-key",
            },
        )
    assert response.status_code == 200
    assert "PUT" in response.headers["access-control-allow-methods"]
    assert "idempotency-key" in response.headers["access-control-allow-headers"].lower()


def test_lm_studio_credential_is_saved_and_never_returned(workspace_tmp_path):
    credentials = MemoryCredentialStore()
    provider = AvailableProvider()
    headers = {"Authorization": f"Bearer {TOKEN}"}
    with TestClient(
        create_app(
            provider,
            SecretStr(TOKEN),
            store=RunStore(workspace_tmp_path / "credential.sqlite3"),
            credential_store=credentials,
        )
    ) as client:
        assert client.get("/providers/lm-studio/credential", headers=headers).json() == {
            "configured": False
        }
        secret = "lm-studio-secret-test-value"
        saved = client.put(
            "/providers/lm-studio/credential", headers=headers, json={"token": secret}
        )
        assert saved.status_code == 200
        assert saved.json() == {"configured": True}
        assert secret not in saved.text
        assert credentials.get() == secret
        assert provider._credential is not None
        assert provider._credential.get_secret_value() == secret
        cleared = client.delete("/providers/lm-studio/credential", headers=headers)
        assert cleared.status_code == 200
        assert cleared.json() == {"configured": False}
        assert credentials.get() is None
        assert provider._credential is None


def test_compatible_provider_settings_and_token_use_named_vault_profile(workspace_tmp_path):
    class ProfileCredentials:
        def __init__(self) -> None:
            self.values: dict[str, str] = {}

        def get(self, profile: str = "lm-studio") -> str | None:
            return self.values.get(profile)

        def set(self, token: str, profile: str = "lm-studio") -> None:
            self.values[profile] = token

        def delete(self, profile: str = "lm-studio") -> None:
            self.values.pop(profile, None)

    credentials = ProfileCredentials()
    router = ProviderRouter(AvailableProvider())
    store = RunStore(workspace_tmp_path / "compatible-provider.sqlite3")
    headers = {"Authorization": f"Bearer {TOKEN}"}
    with TestClient(
        create_app(
            router,
            SecretStr(TOKEN),
            store=store,
            credential_store=credentials,
        )
    ) as client:
        assert client.get("/providers/openai-compatible/config", headers=headers).json() == {
            "endpoint": None,
            "selected_model": None,
        }
        assert (
            client.put(
                "/providers/openai-compatible/config",
                headers=headers,
                json={"endpoint": "http://203.0.113.8"},
            ).status_code
            == 422
        )
        configured = client.put(
            "/providers/openai-compatible/config",
            headers=headers,
            json={"endpoint": "https://api.example.test"},
        )
        assert configured.status_code == 200
        assert configured.json() == {
            "endpoint": "https://api.example.test",
            "selected_model": None,
        }
        token = "compatible-provider-secret-value"
        saved = client.put(
            "/providers/openai-compatible/credential",
            headers=headers,
            json={"token": token},
        )
        assert saved.status_code == 200
        assert saved.json() == {"configured": True}
        assert token not in saved.text
        assert credentials.get("openai-compatible") == token
        assert client.get("/providers/openai-compatible/credential", headers=headers).json() == {
            "configured": True
        }
        cleared = client.delete("/providers/openai-compatible/credential", headers=headers)
        assert cleared.json() == {"configured": False}
        assert credentials.get("openai-compatible") is None

        first = client.post(
            "/providers/openai-compatible/profiles",
            headers=headers,
            json={"id": "account-one", "endpoint": "https://one.example.test"},
        )
        second = client.post(
            "/providers/openai-compatible/profiles",
            headers=headers,
            json={"id": "account-two", "endpoint": "https://two.example.test"},
        )
        assert first.status_code == second.status_code == 201
        assert first.json()["credential_configured"] is False
        token_one, token_two = "account-one-secret", "account-two-secret"
        assert client.put(
            "/providers/openai-compatible/profiles/account-one/credential",
            headers=headers,
            json={"token": token_one},
        ).json() == {"configured": True}
        assert client.put(
            "/providers/openai-compatible/profiles/account-two/credential",
            headers=headers,
            json={"token": token_two},
        ).json() == {"configured": True}
        assert credentials.get("xaa-provider-profile:account-one") == token_one
        assert credentials.get("xaa-provider-profile:account-two") == token_two
        router.openai_compatible_profiles["account-one"] = FixtureCompatibleProvider()
        diagnosis = client.post(
            "/providers/openai-compatible/profiles/account-one/credential/diagnostics",
            headers=headers,
        )
        assert diagnosis.status_code == 200
        assert diagnosis.json()["status"] == "reachable"
        assert diagnosis.json()["model_count"] == 1
        assert token_one not in diagnosis.text
        profile_list = client.get("/providers/openai-compatible/profiles", headers=headers)
        assert profile_list.status_code == 200
        assert [item["id"] for item in profile_list.json()] == ["account-one", "account-two"]
        assert all(item["credential_configured"] for item in profile_list.json())
        assert token_one not in profile_list.text and token_two not in profile_list.text
        duplicate = client.post(
            "/providers/openai-compatible/profiles",
            headers=headers,
            json={"id": "account-one", "endpoint": "https://other.example.test"},
        )
        assert duplicate.status_code == 409
        cleared_profile = client.delete(
            "/providers/openai-compatible/profiles/account-two/credential",
            headers=headers,
        )
        assert cleared_profile.json() == {"configured": False}
        assert credentials.get("xaa-provider-profile:account-two") is None
        run = store.create_run(
            objective="Use the named provider profile",
            acceptance_criteria=["Finish the selected profile run"],
            workspace=None,
            mode="observe",
            model="openai-compatible-profile::account-one::remote/model",
        )
        in_use = client.delete("/providers/openai-compatible/profiles/account-one", headers=headers)
        assert in_use.status_code == 409
        with store.connection() as connection:
            connection.execute("UPDATE runs SET state='completed' WHERE id=?", (run["id"],))
        removed_profile = client.delete(
            "/providers/openai-compatible/profiles/account-one", headers=headers
        )
        assert removed_profile.status_code == 200
        assert removed_profile.json() == {"id": "account-one", "deleted": True}
        assert credentials.get("xaa-provider-profile:account-one") is None
        assert "account-one" not in router.openai_compatible_profiles


def test_compatible_provider_credential_diagnostic_checks_saved_token_without_exposing_details(
    workspace_tmp_path,
):
    credentials = MemoryCredentialStore()
    router = ProviderRouter(AvailableProvider(), FixtureCompatibleProvider())
    headers = {"Authorization": f"Bearer {TOKEN}"}
    with TestClient(
        create_app(
            router,
            SecretStr(TOKEN),
            store=RunStore(workspace_tmp_path / "compatible-credential-diagnostic.sqlite3"),
            credential_store=credentials,
        )
    ) as client:
        missing = client.post(
            "/providers/openai-compatible/credential/diagnostics", headers=headers
        )
        assert missing.status_code == 409
        credentials.set("candidate-secret", "openai-compatible")
        valid = client.post("/providers/openai-compatible/credential/diagnostics", headers=headers)
        assert valid.status_code == 200
        assert valid.json() == {
            "status": "reachable",
            "model_count": 1,
            "message": "The provider returned its model list with the saved token configured. Some providers do not require a token.",
        }
        assert "candidate-secret" not in valid.text
        router.openai_compatible = RejectingCompatibleProvider()
        invalid = client.post(
            "/providers/openai-compatible/credential/diagnostics", headers=headers
        )
        assert invalid.status_code == 200
        assert invalid.json() == {
            "status": "unavailable",
            "model_count": None,
            "message": "The provider model endpoint could not be checked; token validity is unknown.",
        }
        assert "sensitive low-level" not in invalid.text
        router.openai_compatible = AuthenticationRejectingCompatibleProvider()
        rejected = client.post(
            "/providers/openai-compatible/credential/diagnostics", headers=headers
        )
        assert rejected.status_code == 200
        assert rejected.json() == {
            "status": "rejected",
            "model_count": None,
            "message": "The provider rejected the saved token with an authentication error.",
        }
        assert "sensitive provider authentication" not in rejected.text


def test_model_selection_is_exclusive_and_run_id_keeps_adapter(workspace_tmp_path):
    store = RunStore(workspace_tmp_path / "provider-selection.sqlite3")
    router = ProviderRouter(AvailableProvider(), FixtureCompatibleProvider())
    with TestClient(create_app(router, SecretStr(TOKEN), store=store)) as client:
        headers = {"Authorization": f"Bearer {TOKEN}"}
        external = f"{OPENAI_MODEL_PREFIX}remote/model"
        selected = client.put(
            "/providers/openai-compatible/selection",
            headers=headers,
            json={"model": external},
        )
        assert selected.status_code == 200
        with store.connection() as connection:
            assert (
                connection.execute(
                    "SELECT selected_model FROM provider_profiles WHERE id='openai-compatible'"
                ).fetchone()[0]
                == external
            )
            assert (
                connection.execute(
                    "SELECT selected_model FROM provider_profiles WHERE id='lm-studio'"
                ).fetchone()[0]
                is None
            )
        local = client.put(
            "/providers/lm-studio/selection",
            headers=headers,
            json={"model": "fixture/model"},
        )
        assert local.status_code == 200
        with store.connection() as connection:
            assert (
                connection.execute(
                    "SELECT selected_model FROM provider_profiles WHERE id='openai-compatible'"
                ).fetchone()[0]
                is None
            )
            assert (
                connection.execute(
                    "SELECT selected_model FROM provider_profiles WHERE id='lm-studio'"
                ).fetchone()[0]
                == "fixture/model"
            )
        run = store.create_run(
            objective="Keep provider identity",
            acceptance_criteria=[],
            workspace=None,
            mode="observe",
            model=external,
        )
        assert run["model"] == external


def test_brave_search_credential_uses_named_os_vault_profile(workspace_tmp_path):
    class ProfileCredentials:
        def __init__(self):
            self.values: dict[str, str] = {}

        def get(self, profile="lm-studio"):
            return self.values.get(profile)

        def set(self, token, profile="lm-studio"):
            self.values[profile] = token

        def delete(self, profile="lm-studio"):
            self.values.pop(profile, None)

    credentials = ProfileCredentials()
    headers = {"Authorization": f"Bearer {TOKEN}"}
    with TestClient(
        create_app(
            AvailableProvider(),
            SecretStr(TOKEN),
            store=RunStore(workspace_tmp_path / "brave-search-credential.sqlite3"),
            credential_store=credentials,
        )
    ) as client:
        assert client.get("/providers/brave-search/credential", headers=headers).json() == {
            "configured": False
        }
        secret = "brave-search-secret-test-value"
        saved = client.put(
            "/providers/brave-search/credential", headers=headers, json={"token": secret}
        )
        assert saved.status_code == 200
        assert secret not in saved.text
        assert credentials.get("brave-search") == secret
        assert client.get("/providers/brave-search/credential", headers=headers).json() == {
            "configured": True
        }
        assert client.delete("/providers/brave-search/credential", headers=headers).json() == {
            "configured": False
        }


def test_brave_search_diagnostic_checks_provider_without_exposing_credential(
    workspace_tmp_path, monkeypatch
):
    import xaa.api.app as api_app

    class ProfileCredentials:
        def __init__(self):
            self.values: dict[str, str] = {}

        def get(self, profile="lm-studio"):
            return self.values.get(profile)

        def set(self, token, profile="lm-studio"):
            self.values[profile] = token

        def delete(self, profile="lm-studio"):
            self.values.pop(profile, None)

    credentials = ProfileCredentials()
    headers = {"Authorization": f"Bearer {TOKEN}"}
    observed_keys: list[str] = []

    async def diagnose(api_key: str) -> int:
        observed_keys.append(api_key)
        return 1

    monkeypatch.setattr(api_app, "diagnose_search_provider", diagnose)
    with TestClient(
        create_app(
            AvailableProvider(),
            SecretStr(TOKEN),
            store=RunStore(workspace_tmp_path / "brave-search-diagnostic.sqlite3"),
            credential_store=credentials,
        )
    ) as client:
        response = client.post("/providers/brave-search/diagnostics", headers=headers)
        assert response.status_code == 409
        assert "Save a Brave Search API key" in response.json()["detail"]

        secret = "diagnostic-secret-must-not-leak"
        client.put("/providers/brave-search/credential", headers=headers, json={"token": secret})
        response = client.post("/providers/brave-search/diagnostics", headers=headers)
        assert response.status_code == 200
        assert response.json() == {"reachable": True, "result_count": 1}
        assert secret not in response.text
        assert observed_keys == [secret]
