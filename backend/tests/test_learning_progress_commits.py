"""test_learning_progress_commits.py — 回归保护

之前 bug：update_progress 修改 path.steps 后没 await db.commit()，
切页面 get_path 拿到旧 steps（脏数据被 session close 回滚）。
修复：加 await db.commit() + await db.refresh(path)。

这个测试验证 update_progress 内部会调 db.commit() 和 db.refresh(path)，
否则测试会失败（以后任何人不小心去掉 commit/refresh 都会被抓到）。
"""
import pytest
from unittest.mock import AsyncMock, MagicMock

from app.models.learning import LearningPath
from app.api.learning import update_progress, ProgressUpdateRequest


def _make_path(steps=None):
    p = MagicMock(spec=LearningPath)
    p.id = 1
    p.steps = steps or [
        {"id": "s1", "title": "step 1", "completed": False},
        {"id": "s2", "title": "step 2", "completed": False},
    ]
    p.progress = 0.0
    p.status = "active"
    return p


async def test_update_progress_commits_changes():
    """核心：commit 必须被调用，否则 session close 时脏数据被回滚"""
    path = _make_path()
    db = AsyncMock()
    db.execute.return_value = MagicMock(scalar_one_or_none=MagicMock(return_value=path))

    class FakeUser:
        id = 42
        is_admin = False

    req = ProgressUpdateRequest(path_id=1, step_id="s1", completed=True)
    await update_progress(req, FakeUser(), db)

    db.commit.assert_called_once(), "FAIL: update_progress 没调 db.commit()，切页面后状态丢失"
    db.refresh.assert_called_once_with(path), "FAIL: 缺 db.refresh(path)，内存状态可能与 DB 不同步"


async def test_update_progress_uncheck_cascades_subsequent():
    """取消勾选 → 后续步骤自动取消（业务规则保留）"""
    path = _make_path([
        {"id": "s1", "completed": True},
        {"id": "s2", "completed": True},  # 取消 s1 时也取消
    ])
    db = AsyncMock()
    db.execute.return_value = MagicMock(scalar_one_or_none=MagicMock(return_value=path))

    class FakeUser:
        id = 1
        is_admin = False

    req = ProgressUpdateRequest(path_id=1, step_id="s1", completed=False)
    await update_progress(req, FakeUser(), db)

    assert path.steps[0]["completed"] is False
    assert path.steps[1]["completed"] is False, "后续步骤应自动取消"
    db.commit.assert_called_once()