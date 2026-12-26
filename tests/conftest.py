import pytest


@pytest.fixture(autouse=True)
def fake_provider_names(monkeypatch):
    """Lets config files in tests say `llm: fake`. Users never see these names."""
    from loqux import providers

    registry = {kind: {**names, "fake": f"fake:Fake{kind.upper()}"} for kind, names in providers._REGISTRY.items()}
    monkeypatch.setattr(providers, "_REGISTRY", registry)
