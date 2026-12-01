"""测试 Web API 应用工厂：启动、系统接口、错误包络与认证。"""

from src.web_api.app import create_app
from src.web_api.config import WebConfig


def test_app_starts_and_status_ok(web_client):
    """应用可启动，系统状态接口返回运行信息。"""

    response = web_client.get("/api/v1/system/status")

    assert response.status_code == 200
    assert "X-Request-Id" in response.headers

    data = response.json()

    assert data["status"] == "ok"
    assert data["resources"]["document_count"] == 0
    assert data["web_config"]["lan_mode"] is False


def test_system_config_masks_secrets(web_client, monkeypatch):
    """配置接口只返回密钥是否配置，绝不返回密钥原文。"""

    monkeypatch.setenv("DEEPSEEK_API_KEY", "secret-value-123")
    monkeypatch.setenv("OPENAI_API_KEY", "another-secret")
    monkeypatch.setenv("OPENAI_EVALUATOR_MODEL", "gpt-eval-model")

    response = web_client.get("/api/v1/system/config")

    assert response.status_code == 200

    data = response.json()

    generation = data["llm_services"]["generation"]
    assert generation["configured"] is True
    assert generation["api_key_env"] == "DEEPSEEK_API_KEY"
    assert "secret-value-123" not in response.text

    evaluation = data["llm_services"]["evaluation"]
    assert evaluation["configured"] is True
    assert evaluation["model"] == "gpt-eval-model"
    assert "another-secret" not in response.text

    # NLP 冻结配置以实际生效值返回。
    nlp = data["nlp_config"]
    assert nlp["chunking"]["chunk_size"] == 500
    assert nlp["retrieval"]["method"] == "hybrid_rrf"


def test_module_architecture_graph(web_client):
    """模块架构接口返回三层节点与依赖边。"""

    response = web_client.get("/api/v1/modules/architecture")

    assert response.status_code == 200

    data = response.json()

    assert data["layers"] == ["frontend", "web_api", "ai_core"]
    assert len(data["nodes"]) > 20
    assert len(data["edges"]) > 10

    node_ids = {node["id"] for node in data["nodes"]}

    for edge in data["edges"]:
        assert edge["source"] in node_ids
        assert edge["target"] in node_ids


def test_unknown_route_returns_error_envelope(web_client):
    """未知路由返回统一错误包络与 request_id。"""

    response = web_client.get("/api/v1/not-exists")

    assert response.status_code == 404

    data = response.json()

    assert data["error"]["code"] == "not_found"
    assert "request_id" in data
    assert data["request_id"] is not None


def test_validation_error_returns_envelope(web_client):
    """请求参数校验失败返回 422 统一包络。"""

    response = web_client.post(
        "/api/v1/search",
        json={"query": "", "method": "bm25"},
    )

    assert response.status_code == 422

    data = response.json()

    assert data["error"]["code"] == "validation_error"
    assert isinstance(data["error"]["detail"], list)


def test_access_token_protects_api(tmp_path):
    """配置访问令牌后：无令牌 401，带令牌放行，健康状态豁免。"""

    from src.web_api.config import WebConfig
    from src.web_api.dependencies import AppResources
    from src.document_store.document_manager import DocumentManager

    config = WebConfig(
        access_token="test-token",
        observability_db=(
            tmp_path / "obs" / "observability.sqlite3"
        ),
        job_artifact_root=tmp_path / "obs" / "jobs",
        upload_root=tmp_path / "uploads",
        frontend_dist=tmp_path / "web" / "dist",
        registry_path=None,
    )

    resources = AppResources(
        config=config,
        document_manager=DocumentManager(
            registry_path=tmp_path / "registry.sqlite3",
            raw_root=tmp_path / "raw",
            processed_root=tmp_path / "processed",
        ),
    )

    from fastapi.testclient import TestClient

    app = create_app(config=config, resources=resources)

    with TestClient(app) as client:
        # 健康状态豁免。
        response = client.get("/api/v1/system/status")
        assert response.status_code == 200

        # 无令牌被拒绝。
        response = client.get("/api/v1/jobs")
        assert response.status_code == 401
        assert response.json()["error"]["code"] == "unauthorized"

        # 错误令牌被拒绝。
        response = client.get(
            "/api/v1/jobs",
            headers={"X-Access-Token": "wrong"},
        )
        assert response.status_code == 401

        # Bearer 方式通过。
        response = client.get(
            "/api/v1/jobs",
            headers={"Authorization": "Bearer test-token"},
        )
        assert response.status_code == 200

        # X-Access-Token 方式通过。
        response = client.get(
            "/api/v1/jobs",
            headers={"X-Access-Token": "test-token"},
        )
        assert response.status_code == 200
