"""Flask application factory for MemoryMesh."""

from __future__ import annotations

import logging

from flask import Flask, jsonify
from flask_cors import CORS
from werkzeug.exceptions import HTTPException

from backend.api.chat_routes import chat_bp
from backend.api.graph_routes import graph_bp
from backend.api.history_routes import history_bp
from backend.api.memory_routes import memory_bp
from backend.api.query_routes import query_bp
from backend.config import Config
from backend.core.answer_generator import AnswerGenerator
from backend.core.contradiction_detector import ContradictionDetector
from backend.core.entity_resolver import EntityResolver
from backend.core.fact_extractor import FactExtractor
from backend.core.memory_retriever import MemoryRetriever
from backend.core.resolution_engine import ResolutionEngine
from backend.providers.gemini_provider import GeminiProvider
from backend.services.memory_service import MemoryService
from backend.services.provenance_service import ProvenanceService
from backend.services.retrieval_service import RetrievalService
from backend.storage.database import Database
from backend.storage.graph_store import GraphStore
from backend.storage.memory_repository import MemoryRepository
from backend.storage.vector_store import VectorStore


def create_app(
    config_overrides: dict | None = None,
    use_transformer_embeddings: bool = True,
) -> Flask:
    config = Config.from_env(config_overrides)

    app = Flask(__name__)
    app.config["SECRET_KEY"] = config.secret_key
    app.config["MAX_CONTENT_LENGTH"] = config.max_upload_size_bytes
    CORS(app)

    db = Database(config.sqlite_path)
    repo = MemoryRepository(db)
    provider = GeminiProvider(
        api_key=config.gemini_api_key,
        model=config.gemini_model,
        thinking_level=config.gemini_thinking_level,
        request_timeout_seconds=config.gemini_request_timeout_seconds,
        query_budget_seconds=config.gemini_query_budget_seconds,
    )
    vector_store = VectorStore(
        index_dir=config.faiss_index_path,
        embedding_model=config.embedding_model,
        use_transformer=use_transformer_embeddings,
    )
    if use_transformer_embeddings:
        vector_store.warmup()
    graph_store = GraphStore(repo)

    fact_extractor = FactExtractor(provider)
    entity_resolver = EntityResolver(repo)
    retriever = MemoryRetriever(
        repo=repo,
        entity_resolver=entity_resolver,
        vector_store=vector_store,
        similarity_threshold=config.memory_similarity_threshold,
    )
    contradiction_detector = ContradictionDetector(repo=repo, provider=provider)
    resolution_engine = ResolutionEngine()
    answer_generator = AnswerGenerator(
        provider,
        entity_resolver=entity_resolver,
    )

    memory_service = MemoryService(
        repo=repo,
        fact_extractor=fact_extractor,
        entity_resolver=entity_resolver,
        retriever=retriever,
        contradiction_detector=contradiction_detector,
        resolution_engine=resolution_engine,
        vector_store=vector_store,
        graph_store=graph_store,
        conflict_review_threshold=config.conflict_review_threshold,
    )
    provenance_service = ProvenanceService(repo)
    retrieval_service = RetrievalService(
        repo=repo,
        provider=provider,
        retriever=retriever,
        answer_generator=answer_generator,
        max_retrieved_memories=config.max_retrieved_memories,
    )

    app.extensions["memorymesh"] = {
        "config": config,
        "db": db,
        "repo": repo,
        "provider": provider,
        "vector_store": vector_store,
        "graph_store": graph_store,
        "entity_resolver": entity_resolver,
        "memory_service": memory_service,
        "provenance_service": provenance_service,
        "retrieval_service": retrieval_service,
    }

    @app.route("/api/health", methods=["GET"])
    def health():
        return jsonify(
            {
                "status": "ok",
                "service": "MemoryMesh",
                "llm_enabled": provider.llm_enabled,
                "gemini_model": config.gemini_model,
                "database": "sqlite",
            }
        ), 200

    app.register_blueprint(memory_bp)
    app.register_blueprint(query_bp)
    app.register_blueprint(chat_bp)
    app.register_blueprint(graph_bp)
    app.register_blueprint(history_bp)

    app_logger = logging.getLogger(__name__)

    @app.errorhandler(HTTPException)
    def handle_http_exception(exc: HTTPException):
        return jsonify({"error": exc.description}), exc.code

    @app.errorhandler(Exception)
    def handle_unexpected_exception(exc: Exception):
        app_logger.exception("Unhandled exception in Flask request")
        return jsonify({"error": "Internal server error."}), 500

    return app


if __name__ == "__main__":
    import os

    application = create_app()
    debug_mode = os.getenv("FLASK_ENV", "development").strip().lower() == "development"
    use_reloader = os.getenv("FLASK_USE_RELOADER", "false").strip().lower() == "true"
    application.run(
        host="127.0.0.1",
        port=5000,
        debug=debug_mode,
        use_reloader=use_reloader,
        threaded=True,
    )
