"""Round 7 回归测试：禁网容器代码沙箱（AST/诚实降级/超时/截断/限流）+ 全链路健康度与可观测性"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.api.health import router as health_router
from app.api.learning import router as learning_router
from app.core.rate_limit import rate_limiter
from app.core.security import get_current_user, get_optional_user
from app.models.user import User
from app.services.code_sandbox import (
    UNAVAILABLE_MSG,
    CodeSandboxService,
    SandboxExecutionRaw,
    ast_security_check,
    build_docker_command,
    code_sandbox,
    truncate_combined_output,
)
from app.services.observability import compute_percentile, observability


@pytest.mark.parametrize(
    "bad_code",
    [
        "import subprocess\nsubprocess.run(['echo', 'hi'])",
        "from subprocess import Popen\nPopen(['id'])",
        "import socket\ns = socket.socket()",
        "import os\nos.system('whoami')",
        "import os as _os\n_os.popen('ls')",
        "from os import system\nsystem('ls')",
        "import ctypes\nctypes.CDLL(None)",
        "import pty\npty.spawn('/bin/sh')",
        "import urllib.request",
        "import requests",
        "eval('1 + 1')",
        "exec('print(1)')",
        "__import__('os')",
        "import os\nprint(os.environ)",
    ],
)
def test_ast_security_check_blocks_dangerous_code(bad_code: str):
    ok, kind, msg = ast_security_check(bad_code)
    assert ok is False
    assert kind == "blocked"
    assert "安全策略拦截" in msg


def test_ast_security_check_allows_benign_ml_code_and_reports_syntax_error():
    good_code = (
        "import torch\n"
        "import numpy as np\n"
        "from sklearn.linear_model import LinearRegression\n"
        "x = torch.tensor([1.0, 2.0, 3.0])\n"
        "print(x.mean().item(), np.sum([1, 2, 3]))\n"
    )
    ok, kind, msg = ast_security_check(good_code)
    assert ok is True
    assert kind == "" and msg == ""

    ok_syn, kind_syn, _ = ast_security_check("def broken(:\n  pass")
    assert ok_syn is False and kind_syn == "syntax"

    ok_emp, kind_emp, _ = ast_security_check("   \n\t ")
    assert ok_emp is False and kind_emp == "empty"


def test_build_docker_command_enforces_hard_isolation():
    cmd = build_docker_command(
        mode="docker_run",
        docker_bin="docker",
        image="zhixue-sandbox:latest",
        memory_limit="512m",
        cpus="0.5",
        pids_limit=32,
    )
    joined = " ".join(cmd)
    for required in (
        "--rm",
        "--network=none",
        "--read-only",
        "/tmp:rw,noexec,nosuid,size=16m",
        "--memory=512m",
        "--memory-swap=512m",
        "--cpus=0.5",
        "--pids-limit=32",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--user=65534:65534",
        "zhixue-sandbox:latest",
    ):
        assert required in joined


@pytest.mark.asyncio
async def test_sandbox_honest_degradation_never_runs_on_host(tmp_path: Path, monkeypatch):
    """Docker 不可用时严格返回 sandbox_unavailable，绝不在宿主机裸跑代码。"""
    observability.reset()
    svc = CodeSandboxService()

    async def fake_unavailable():
        return {"status": "degraded", "available": False, "detail": "docker missing"}

    monkeypatch.setattr(svc, "probe_health", fake_unavailable)

    marker = tmp_path / "should_not_exist.txt"
    code = f"open(r'{marker}', 'w').write('pwned')\nprint('ran')"
    res = await svc.run(code)
    assert res["status"] == "sandbox_unavailable"
    assert res["stderr"] == UNAVAILABLE_MSG
    assert not marker.exists()


@pytest.mark.asyncio
async def test_sandbox_mock_container_ok_timeout_and_truncation():
    observability.reset()

    # 1) 正常 PyTorch 输出
    async def exec_ok(code: str, timeout_s: int) -> SandboxExecutionRaw:
        assert "import torch" in code
        assert timeout_s == 5
        return SandboxExecutionRaw(returncode=0, stdout=b"tensor(2.0)\n", stderr=b"")

    svc_ok = CodeSandboxService(executor=exec_ok)
    res_ok = await svc_ok.run("import torch\nprint(torch.tensor(2.0))", timeout=99)
    assert res_ok["status"] == "ok"
    assert "tensor(2.0)" in res_ok["stdout"]
    assert res_ok["truncated"] is False

    # 2) AST 拦截
    res_blk = await svc_ok.run("import subprocess\nsubprocess.run(['ls'])")
    assert res_blk["status"] == "blocked"
    assert "subprocess" in res_blk["stderr"]

    # 3) 超时强杀（5s 硬上限）
    async def exec_timeout(code: str, timeout_s: int) -> SandboxExecutionRaw:
        return SandboxExecutionRaw(
            returncode=-9,
            stdout=b"",
            stderr=f"执行超时：已超过 {timeout_s} 秒硬限制并强制终止隔离容器".encode("utf-8"),
            timed_out=True,
        )

    svc_to = CodeSandboxService(executor=exec_timeout)
    res_to = await svc_to.run("while True:\n  pass", timeout=5)
    assert res_to["status"] == "timeout"
    assert "5 秒" in res_to["stderr"]

    # 4) 16KB 合并截断
    big_out = b"A" * 30000
    big_err = b"E" * 4000
    out_text, err_text, truncated = truncate_combined_output(big_out, big_err, max_bytes=16384)
    assert truncated is True
    assert "截断" in out_text or "截断" in err_text
    assert len(out_text.encode("utf-8")) + len(err_text.encode("utf-8")) <= 16600

    async def exec_big(code: str, timeout_s: int) -> SandboxExecutionRaw:
        return SandboxExecutionRaw(returncode=0, stdout=big_out, stderr=big_err)

    svc_big = CodeSandboxService(executor=exec_big)
    res_big = await svc_big.run("print('A' * 30000)")
    assert res_big["status"] == "ok"
    assert res_big["truncated"] is True


def test_observability_percentiles_tokens_and_patch_hit_rate():
    observability.reset()
    assert compute_percentile([], 50) == 0.0
    assert compute_percentile([100.0, 200.0, 300.0, 400.0, 500.0], 50) == 300.0
    assert compute_percentile([10.0, 20.0, 30.0, 40.0, 100.0], 95) >= 80.0

    observability.record_llm_call(
        tier="main", model="deepseek-chat", duration_ms=1200,
        prompt_tokens=300, completion_tokens=500, total_tokens=800, status="ok",
    )
    observability.record_llm_call(
        tier="fast", model="fast-model", duration_ms=400,
        prompt_tokens=150, completion_tokens=100, total_tokens=250, status="ok",
    )
    observability.record_llm_call(
        tier="fast", model="fast-model", duration_ms=600,
        prompt_tokens=50, completion_tokens=50, total_tokens=100, status="error", error="boom",
    )
    observability.record_patch_attempt(succeeded=True)
    observability.record_patch_attempt(succeeded=True)
    observability.record_patch_attempt(succeeded=False)
    observability.record_sandbox_run("ok", 850)
    observability.record_sandbox_run("blocked", 2)

    snap = observability.snapshot()
    assert snap["llm"]["total_calls"] == 3
    assert snap["llm"]["total_errors"] == 1
    assert snap["llm"]["total_tokens"] == 1150
    assert snap["llm"]["total_prompt_tokens"] == 500
    assert snap["llm"]["total_completion_tokens"] == 650
    assert snap["llm"]["p50_ms"] == 600.0
    assert snap["llm"]["p95_ms"] >= 1100.0
    assert snap["llm"]["tiers"]["main"]["call_count"] == 1
    assert snap["llm"]["tiers"]["fast"]["call_count"] == 2
    assert snap["surgical_patch"]["attempted"] == 3
    assert snap["surgical_patch"]["succeeded"] == 2
    assert snap["surgical_patch"]["fallback_full_rewrite"] == 1
    assert snap["surgical_patch"]["hit_rate_pct"] == pytest.approx(66.67, abs=0.01)
    assert snap["sandbox"]["total"] == 2
    assert snap["sandbox"]["ok"] == 1
    assert snap["sandbox"]["blocked"] == 1


def test_sandbox_endpoint_auth_and_rate_limit(monkeypatch):
    rate_limiter.reset()
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    monkeypatch.setenv("SANDBOX_RATE_LIMIT_PER_MINUTE", "2")

    app = FastAPI()
    app.include_router(learning_router, prefix="/api/learning")

    # 1) 未登录 401
    client = TestClient(app)
    resp_unauth = client.post("/api/learning/sandbox/run", json={"code": "print(1)"})
    assert resp_unauth.status_code == 401

    # 2) 登录后 AST 拦截返回 200 blocked，第 3 次触发 429 限流
    fake_user = User(id=77, username="tester", hashed_password="x", is_active=True, is_admin=False)
    app.dependency_overrides[get_current_user] = lambda: fake_user

    async def fake_unavailable():
        return {"status": "degraded", "available": False, "detail": "no docker"}

    monkeypatch.setattr(code_sandbox, "probe_health", fake_unavailable)

    r1 = client.post("/api/learning/sandbox/run", json={"code": "import socket"})
    assert r1.status_code == 200 and r1.json()["status"] == "blocked"
    r2 = client.post("/api/learning/sandbox/run", json={"code": "print(123)"})
    assert r2.status_code == 200 and r2.json()["status"] == "sandbox_unavailable"
    r3 = client.post("/api/learning/sandbox/run", json={"code": "print(456)"})
    assert r3.status_code == 429
    assert "Retry-After" in r3.headers
    rate_limiter.reset()


def test_health_full_public_vs_admin_visibility(monkeypatch):
    observability.reset()
    observability.record_llm_call(
        tier="main", model="deepseek-chat", duration_ms=900,
        prompt_tokens=100, completion_tokens=200, total_tokens=300, status="ok",
    )

    app = FastAPI()
    app.include_router(health_router, prefix="/api")

    async def fake_sb_probe():
        return {
            "status": "degraded",
            "available": False,
            "mode": "docker_run",
            "image": "zhixue-sandbox:latest",
            "timeout_seconds": 5,
            "memory_limit": "512m",
            "detail": "docker unavailable",
        }

    monkeypatch.setattr(code_sandbox, "probe_health", fake_sb_probe)

    client = TestClient(app)

    # 1) 匿名访客：仅公开五维状态灯，不泄漏 latency / telemetry
    app.dependency_overrides[get_optional_user] = lambda: None
    r_pub = client.get("/api/health/full")
    assert r_pub.status_code == 200
    d_pub = r_pub.json()
    assert d_pub["detailed"] is False
    assert "telemetry" not in d_pub
    assert set(d_pub["checks"].keys()) == {
        "database", "knowledge_base", "llm", "code_sandbox", "mediapipe_assets"
    }
    assert "latency_ms" not in d_pub["checks"]["database"]

    # 2) 普通用户：同样不泄漏明细
    normal_user = User(id=88, username="student", hashed_password="x", is_active=True, is_admin=False)
    app.dependency_overrides[get_optional_user] = lambda: normal_user
    r_stu = client.get("/api/health/full")
    assert r_stu.status_code == 200 and r_stu.json()["detailed"] is False

    # 3) 管理员：返回完整五维诊断 + telemetry 指标账本
    admin_user = User(id=1, username="admin", hashed_password="x", is_active=True, is_admin=True)
    app.dependency_overrides[get_optional_user] = lambda: admin_user
    r_adm = client.get("/api/health/full")
    assert r_adm.status_code == 200
    d_adm = r_adm.json()
    assert d_adm["detailed"] is True
    assert d_adm["status"] in ("healthy", "degraded", "unhealthy")
    assert d_adm["checks"]["database"]["engine"] in ("sqlite", "postgresql")
    assert isinstance(d_adm["checks"]["database"]["latency_ms"], (int, float))
    assert "published_domains" in d_adm["checks"]["knowledge_base"]
    assert "main_model" in d_adm["checks"]["llm"]
    assert "fast_model" in d_adm["checks"]["llm"]
    assert d_adm["checks"]["code_sandbox"]["available"] is False
    assert "files_present" in d_adm["checks"]["mediapipe_assets"]
    assert d_adm["telemetry"]["llm"]["total_tokens"] == 300
