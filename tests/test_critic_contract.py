import importlib
import io
import json
from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient
from PIL import Image
import pytest


@pytest.fixture
def critic():
    return importlib.import_module("app.main")


@pytest.fixture
def image_bytes():
    stream = io.BytesIO()
    Image.new("RGB", (256, 256), "white").save(stream, "PNG")
    return stream.getvalue()


def configured_environment(monkeypatch, provider="qwen", policy="configured-provider"):
    monkeypatch.setenv("LLM_PROVIDER", provider)
    monkeypatch.setenv("LLM_API_KEY", "test-provider-key")
    monkeypatch.setenv("AURALINK_CRITIC_INTERNAL_TOKEN", "test-internal-token")
    monkeypatch.setenv("AURALINK_CRITIC_EXECUTION_POLICY", policy)


def test_health_reports_degraded_without_using_provider(critic):
    with TestClient(critic.app) as client:
        response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "degraded"
    assert response.json()["model_configured"] is False


@pytest.mark.parametrize("provider,policy,available,reason", [
    ("qwen", "configured-provider", True, "READY_FOR_CONTROLLED_EVALUATION"),
    ("qwen", "isolated-stub-only", False, "EXECUTION_POLICY_BLOCKED"),
    ("qwen", "invalid", False, "EXECUTION_POLICY_INVALID"),
    ("deepseek", "configured-provider", False, "PROVIDER_UNCONFIGURED"),
    ("stub", "isolated-stub-only", True, "READY_FOR_CONTROLLED_EVALUATION"),
])
def test_readiness_is_authenticated_policy_inspection(critic, monkeypatch, provider, policy, available, reason):
    configured_environment(monkeypatch, provider, policy)
    def no_client(*args, **kwargs):
        raise AssertionError("Readiness must not construct a model client")
    monkeypatch.setattr(critic, "VisionLLM", no_client)
    with TestClient(critic.app) as client:
        assert client.get("/api/v1/readiness").status_code == 401
        response = client.get("/api/v1/readiness", headers={"X-Auralink-Critic-Token": "test-internal-token"})
    assert response.status_code == 200
    assert response.json()["evaluation_available"] is available
    assert response.json()["reason"] == reason
    assert response.json()["execution_policy"] == policy
    assert "test-provider-key" not in response.text and "test-internal-token" not in response.text


def test_evaluation_authentication_precedes_image_or_model_work(critic, monkeypatch):
    configured_environment(monkeypatch, provider="stub", policy="isolated-stub-only")
    async def forbidden(*args, **kwargs):
        raise AssertionError("Unauthenticated request reached image processing")
    monkeypatch.setattr(critic, "prepare_image", forbidden)
    with TestClient(critic.app) as client:
        response = client.post("/api/v1/evaluations", files={"image": ("invalid.png", b"not-image", "image/png")})
    assert response.status_code == 401


@pytest.mark.parametrize("profile,expected", [
    ("authoritative_four", ["qiyun_yijing", "bimo_se_cai_zaoxing", "style_tradition_innovation", "composition_space"]),
    ("requested_four", ["work_quality", "painting_technique", "style", "composition"]),
])
def test_stub_runs_real_nine_step_profile_and_score_free_response(critic, monkeypatch, tmp_path, image_bytes, profile, expected):
    configured_environment(monkeypatch, provider="stub", policy="isolated-stub-only")
    state = tmp_path / "critic-state.json"
    monkeypatch.setenv("CRITIC_STUB_STATE_FILE", str(state))
    with TestClient(critic.app) as client:
        response = client.post("/api/v1/evaluations", files={"image": ("painting.png", image_bytes, "image/png")},
            data={"profile": profile, "title": "Local contract fixture"},
            headers={"X-Auralink-Critic-Token": "test-internal-token"})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["meta"]["profile"] == profile and body["meta"]["rounds"] == 2
    assert body["meta"]["scoring_used"] is False and body["meta"]["partial"] is False
    assert [x["dimension_id"] for x in body["report"]["dimension_assessments"]] == expected
    assert [x["dimension_id"] for x in body["expert_assessments"]] == expected
    assert json.loads(state.read_text()) == {"evaluation_requests": 1, "model_steps": 9, "external_provider_calls": 0}


def report_cases():
    fixture = Path(__file__).with_name("fixtures") / "critic-report-v1.json"
    data = json.loads(fixture.read_text(encoding="utf-8"))
    assert data["version"] == 1
    assert {(c["profile"], c["scenario"]) for c in data["cases"]} == {
        (profile, scenario)
        for profile in ("authoritative_four", "requested_four")
        for scenario in ("normal", "blank-bullets", "blank-conclusion")
    }
    return data["cases"]


@pytest.fixture
def normal_result():
    return next(case["result"] for case in report_cases() if case["scenario"] == "normal")


def evaluate_report(critic, monkeypatch, image_bytes, result):
    # Stub only the remote SDK boundary. Keep the production JSON parser,
    # structured-output retries, nine-step orchestration and HTTP mapping.
    configured_environment(monkeypatch)
    monkeypatch.setenv("LLM_MODEL", result["meta"]["model"])
    experts = iter(result["expert_assessments"] * 2)
    calls = 0

    async def complete(**kwargs):
        nonlocal calls
        calls += 1
        payload = next(experts, result["report"])
        message = SimpleNamespace(content=json.dumps(payload))
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])

    chat = SimpleNamespace(completions=SimpleNamespace(create=complete))
    monkeypatch.setattr("openai.AsyncOpenAI", lambda **kwargs: SimpleNamespace(chat=chat))
    with TestClient(critic.app) as client:
        response = client.post("/api/v1/evaluations", files={"image": ("painting.png", image_bytes, "image/png")},
            data={"profile": result["meta"]["profile"]},
            headers={"X-Auralink-Critic-Token": "test-internal-token"})
    assert calls == 9, "A semantically invalid conclusion must not trigger a paid retry"
    return response


@pytest.mark.parametrize("case", report_cases(), ids=lambda case: case["id"])
def test_final_report_contract(critic, monkeypatch, image_bytes, case):
    result = case["result"]
    response = evaluate_report(critic, monkeypatch, image_bytes, result)
    if case["accepted"]:
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["report"] == result["report"]
        assert body["expert_assessments"] == result["expert_assessments"]
        for key in ("profile", "model", "rounds", "partial", "scoring_used"):
            actual, expected = body["meta"][key], result["meta"][key]
            assert type(actual) is type(expected) and actual == expected, key
    else:
        assert response.status_code == 502
        assert response.headers["X-Auralink-Critic-Error"] == "INVALID_RESPONSE"
        assert set(response.json()) == {"detail"}


@pytest.mark.parametrize("conclusion", ["", " \t\r\n\u00a0\u3000\u0085\u001c\u001f\ufeff"], ids=["empty", "whitespace"])
def test_blank_last_conclusion_rejected_without_retry(critic, monkeypatch, image_bytes, normal_result, conclusion):
    normal_result["report"]["dimension_assessments"][-1]["conclusion"] = conclusion
    response = evaluate_report(critic, monkeypatch, image_bytes, normal_result)
    assert response.status_code == 502
    assert response.headers["X-Auralink-Critic-Error"] == "INVALID_RESPONSE"
    assert normal_result["report"]["work_overview"] not in response.text


def test_valid_conclusion_preserves_original_text(critic, monkeypatch, image_bytes, normal_result):
    conclusion = "\ufeff 画中有留白。\u3000"
    normal_result["report"]["dimension_assessments"][-1]["conclusion"] = conclusion
    response = evaluate_report(critic, monkeypatch, image_bytes, normal_result)
    assert response.status_code == 200
    assert response.json()["report"]["dimension_assessments"][-1]["conclusion"] == conclusion


def test_incomplete_dimensions_keep_existing_failure_mapping(critic, monkeypatch, image_bytes, normal_result):
    normal_result["report"]["dimension_assessments"].pop()
    response = evaluate_report(critic, monkeypatch, image_bytes, normal_result)
    assert response.status_code == 502
    assert "X-Auralink-Critic-Error" not in response.headers


@pytest.mark.parametrize("profile,image,status", [("unknown-profile", b"invalid", 422), ("authoritative_four", b"invalid", 422)])
def test_invalid_profile_or_image_is_rejected(critic, monkeypatch, profile, image, status):
    configured_environment(monkeypatch, provider="stub", policy="isolated-stub-only")
    with TestClient(critic.app) as client:
        response = client.post("/api/v1/evaluations", files={"image": ("invalid.png", image, "image/png")},
            data={"profile": profile}, headers={"X-Auralink-Critic-Token": "test-internal-token"})
    assert response.status_code == status


def test_real_provider_is_blocked_by_default_policy(critic, monkeypatch, image_bytes):
    configured_environment(monkeypatch, policy="isolated-stub-only")
    with TestClient(critic.app) as client:
        response = client.post("/api/v1/evaluations", files={"image": ("painting.png", image_bytes, "image/png")},
            headers={"X-Auralink-Critic-Token": "test-internal-token"})
    assert response.status_code == 503
    assert response.json()["detail"] == "EXECUTION_POLICY_BLOCKED"
