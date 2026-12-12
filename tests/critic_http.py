"""Explicit cross-checkout test, invoked only by scripts/check_critic_contract.py."""
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
from threading import Thread

from PIL import Image
import uvicorn

from scripts.check_critic_contract import require_surefire_reports

TESTS = Path(__file__).resolve().parent


# Run the actual Web parser against Core's HTTP-derived payloads, selected by fixture ID.
WEB_CHECK = """
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {parsePaintingCritiqueTask} from "./lib/painting-insight-contracts.ts";
import {critiquePayload, paintingId} from "./tests/fixtures/painting-insights.ts";
import samples from "./tests/fixtures/critic-report-v1.json" with {type: "json"};

const canonical = JSON.parse(readFileSync(0, "utf8"));
const accepted = samples.cases.filter(sample => sample.accepted);
assert.deepEqual(Object.keys(canonical).sort(), accepted.map(sample => sample.id).sort());
for (const {id, profile, result} of accepted) {
    const payload = {...critiquePayload(), profile};
    const actual = parsePaintingCritiqueTask({...payload, result: canonical[id]}, paintingId);
    const expected = parsePaintingCritiqueTask({...payload, result}, paintingId);
    assert.deepEqual(actual.result, expected.result, id);
    console.log(id, "Core -> Web parsed");
}
"""


def stub_replies():
    # Java sends one request per case, in file order. Each uses 4 + 4 + 1 replies.
    for case in json.loads((TESTS / "fixtures/critic-report-v1.json").read_text(encoding="utf-8"))["cases"]:
        yield from case["result"]["expert_assessments"] * 2
        yield case["result"]["report"]


def test_core_critic_http(monkeypatch, tmp_path):
    from app import llm, main

    core = Path(os.environ["CORE_CHECKOUT"])
    shutil.copyfile(core / "pom.xml", tmp_path / "pom.xml")
    for tree in ("src/main/java", "src/test/java"):
        shutil.copytree(core / tree, tmp_path / tree)
    fixture = Path("src/test/resources/critic-report-v1.json")
    (tmp_path / fixture.parent).mkdir()
    shutil.copyfile(core / fixture, tmp_path / fixture)
    shutil.copy(TESTS / "CriticHttpContractTest.java", tmp_path / "src/test/java")
    Image.new("RGB", (256, 256), "white").save(tmp_path / "input.png")

    state = tmp_path / "state.json"
    replies = stub_replies()
    monkeypatch.setenv("LLM_PROVIDER", "stub")
    monkeypatch.setenv("LLM_MODEL", "stub")
    monkeypatch.setenv("AURALINK_CRITIC_INTERNAL_TOKEN", "test-internal-token")
    monkeypatch.setenv("AURALINK_CRITIC_EXECUTION_POLICY", "isolated-stub-only")
    monkeypatch.setenv("CRITIC_STUB_STATE_FILE", str(state))
    monkeypatch.setattr(llm, "_stub_payload", lambda *_: next(replies))

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(main.app, log_level="error", ws="none"))
        thread = Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            subprocess.run([
                "mvn", "-o", "-B", "-q",
                "-Dtest=CriticResponseValidatorTest,PythonCriticProviderTest,CriticHttpContractTest", "test",
            ], cwd=tmp_path, env={**os.environ, "TEST_CRITIC_PORT": str(port)}, check=True, timeout=180)
        finally:
            server.should_exit = True
            thread.join(timeout=5)
    assert not thread.is_alive()
    require_surefire_reports(tmp_path / "target/surefire-reports")
    subprocess.run(["node", "--experimental-transform-types", "--input-type=module", "-e", WEB_CHECK],
                   cwd=os.environ["WEB_CHECKOUT"], input=(tmp_path / "canonical.json").read_bytes(), check=True)
    counts = json.loads(state.read_text(encoding="utf-8"))
    assert counts == {"evaluation_requests": 6, "model_steps": 54, "external_provider_calls": 0}
    print(counts)
