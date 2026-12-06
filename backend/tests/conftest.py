"""Pytest fixtures for MemoryMesh backend tests."""

from __future__ import annotations

import pytest

from backend.app import create_app


@pytest.fixture()
def app(tmp_path):
    application = create_app(
        config_overrides={
            "database_url": "sqlite:///:memory:",
            "faiss_index_path": str(tmp_path / "faiss"),
            "gemini_api_key": "",
        },
        use_transformer_embeddings=False,
    )
    application.config["TESTING"] = True
    yield application
    application.extensions["memorymesh"]["db"].close()


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def services(app):
    return app.extensions["memorymesh"]
