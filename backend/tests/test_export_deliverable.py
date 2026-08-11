"""导出交付物 4 用例（spec §5）

校验 export_deliverable.py 产物：
1. 目录结构完整（README + profiles.json + 3 samples + kb_slice）
2. 3 sample 都有画像/中间/资源 3 段
3. 3 sample 对应 3 个差异化画像（P1/P2/P3）
4. README 含合规/脱敏声明
"""
import json
import pytest
from pathlib import Path

from scripts.export_deliverable import export


def _case(pid: str, summary: str, topic: str, expected_diff: str,
          core_points: list, content: str, debate: dict, review: dict, coverage: float) -> dict:
    return {
        "id": f"{pid}_demo_document",
        "profile_id": pid,
        "profile": {"summary": summary, "dimensions": {"education": summary}},
        "topic": topic,
        "message": "test message",
        "resource_type": "document",
        "expected_difficulty": expected_diff,
        "core_points": core_points,
        "content": content,
        "debate": debate,
        "review": review,
        "hallucinated": False,
        "fit_matched": True,
        "coverage": coverage,
    }


@pytest.fixture
def sample_data(tmp_path):
    cases = [
        _case("P1", "本科CS", "X1", "中级",
              ["a", "b", "c", "d"], "content-P1",
              {"challenges": [], "summary": "无质疑"},
              {"status": "pass", "reasons": [], "evidence": ["kb/ch1"]},
              1.0),
        _case("P2", "工科非CS", "X2", "入门",
              ["a", "b", "c", "d"], "content-P2",
              {"challenges": [], "summary": "无质疑"},
              {"status": "pass", "reasons": [], "evidence": ["kb/ch2"]},
              0.8),
        _case("P3", "在职转岗", "X3", "中高级",
              ["a", "b", "c", "d"], "content-P3",
              {"challenges": [], "summary": "无质疑"},
              {"status": "pass", "reasons": [], "evidence": ["kb/ch3"]},
              1.0),
    ]
    out_dir = tmp_path / "deliverable"
    out_dir.mkdir(parents=True)
    cases_path = tmp_path / "eval_cases.json"
    cases_path.write_text(json.dumps(cases, ensure_ascii=False), encoding="utf-8")
    return tmp_path, out_dir, cases


def test_export_creates_full_structure(sample_data):
    """spec §3.2：目录结构 deliverable/{README, kb_slice/README, profiles.json, samples/3}"""
    tmp_path, out_dir, _ = sample_data
    export(cases_path=tmp_path / "eval_cases.json", out_dir=out_dir)
    assert (out_dir / "README.md").exists()
    assert (out_dir / "profiles.json").exists()
    assert (out_dir / "kb_slice" / "README.md").exists()
    samples = out_dir / "samples"
    assert samples.is_dir()
    sample_files = list(samples.glob("sample_*.json"))
    assert len(sample_files) == 3


def test_each_sample_has_three_sections(sample_data):
    """spec §3.3：每个 sample 含输入画像 + 中间决策 + 最终资源"""
    tmp_path, out_dir, _ = sample_data
    export(cases_path=tmp_path / "eval_cases.json", out_dir=out_dir)
    for sample_file in (out_dir / "samples").glob("sample_*.json"):
        data = json.loads(sample_file.read_text(encoding="utf-8"))
        assert "input_profile" in data
        assert "multi_agent_trace" in data
        assert "generated_resource" in data


def test_three_profiles_are_differentiated(sample_data):
    """spec §3.1：3 个样本对应 3 个画像（P1/P2/P3）"""
    tmp_path, out_dir, _ = sample_data
    export(cases_path=tmp_path / "eval_cases.json", out_dir=out_dir)
    profiles = json.loads((out_dir / "profiles.json").read_text(encoding="utf-8"))
    profile_ids = {p["profile_id"] for p in profiles}
    assert profile_ids == {"P1", "P2", "P3"}


def test_readme_contains_compliance_statement(sample_data):
    """spec §4 + P0-11：README 含数据合规/脱敏声明"""
    tmp_path, out_dir, _ = sample_data
    export(cases_path=tmp_path / "eval_cases.json", out_dir=out_dir)
    readme = (out_dir / "README.md").read_text(encoding="utf-8")
    assert "合规" in readme or "脱敏" in readme
    assert "合成" in readme or "非真实" in readme