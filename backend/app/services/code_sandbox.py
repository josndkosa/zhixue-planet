"""后端禁网限额隔离容器代码沙箱服务（原生支持 CPU 版 torch / scikit-learn / numpy）。

安全红线：
1. 静态 AST 预检拦截危险模块导入与系统调用；
2. 生产执行强制通过受控 Docker 容器施加 --network=none、--read-only、内存/CPU/PIDs 硬限额；
3. 当宿主机未安装或未启动 Docker 沙箱服务时，严格遵循「诚实降级原则」返回
   status="sandbox_unavailable"，绝不在宿主机裸跑 exec() 或无隔离 subprocess！
"""
from __future__ import annotations

import ast
import asyncio
import shutil
import time
from dataclasses import dataclass
from typing import Awaitable, Callable, Optional

from app import config as app_config
from app.services.observability import observability

UNAVAILABLE_MSG = "安全容器沙箱服务未启动（需启动 Docker 沙箱容器以安全运行 PyTorch/Sklearn 代码）"
TRUNCATION_SUFFIX = "\n... [输出已截断，超过 16KB 上限]"

# 禁止导入的高危模块（防逃逸、防外网、防子进程、防底层内存操纵）
FORBIDDEN_IMPORTS = frozenset({
    "subprocess",
    "socket",
    "ctypes",
    "pty",
    "shutil",
    "multiprocessing",
    "urllib",
    "http",
    "requests",
    "httpx",
    "aiohttp",
    "ftplib",
    "smtplib",
    "telnetlib",
    "paramiko",
    "resource",
    "signal",
    "posix",
    "nt",
    "winreg",
    "_thread",
    "importlib",
    "builtins",
    "webbrowser",
    "sysconfig",
})

# 禁止从 os 等模块直接导入的危险成员
FORBIDDEN_OS_NAMES = frozenset({
    "system",
    "popen",
    "fork",
    "forkpty",
    "kill",
    "killpg",
    "remove",
    "unlink",
    "rmdir",
    "removedirs",
    "chmod",
    "chown",
    "chroot",
    "symlink",
    "link",
    "replace",
    "rename",
    "renames",
    "environ",
    "putenv",
    "unsetenv",
    "setuid",
    "setgid",
    "startfile",
    "execv",
    "execl",
    "execle",
    "execlp",
    "execve",
    "execvp",
    "execvpe",
    "spawnl",
    "spawnle",
    "spawnlp",
    "spawnlpe",
    "spawnv",
    "spawnve",
    "spawnvp",
    "spawnvpe",
})

# 禁止直接调用的内置危险函数
FORBIDDEN_BUILTINS = frozenset({
    "eval",
    "exec",
    "compile",
    "__import__",
    "breakpoint",
    "input",
})

# 禁止在任意对象上调用的高危方法名（结合 os 别名检查）
FORBIDDEN_CALL_ATTRS = frozenset({
    "system",
    "popen",
    "fork",
    "forkpty",
    "kill",
    "killpg",
    "chmod",
    "chown",
    "chroot",
    "putenv",
    "unsetenv",
    "setuid",
    "setgid",
    "startfile",
    "execv",
    "execl",
    "execle",
    "execlp",
    "execve",
    "execvp",
    "execvpe",
    "spawnl",
    "spawnle",
    "spawnlp",
    "spawnlpe",
    "spawnv",
    "spawnve",
    "spawnvp",
    "spawnvpe",
})


@dataclass
class SandboxExecutionRaw:
    """底层容器执行器返回的原始字节结果。"""
    returncode: int
    stdout: bytes
    stderr: bytes
    timed_out: bool = False


ContainerExecutorFn = Callable[[str, int], Awaitable[SandboxExecutionRaw]]


def ast_security_check(code: str) -> tuple[bool, str, str]:
    """静态 AST 安全预检。

    返回: (ok, error_kind, message)
    - error_kind: "" | "empty" | "syntax" | "blocked"
    """
    if not code or not code.strip():
        return False, "empty", "代码内容不能为空"

    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        line_info = f"第 {exc.lineno} 行" if exc.lineno else "未知位置"
        return False, "syntax", f"语法错误（{line_info}）：{exc.msg}"

    # 跟踪 os 别名（如 `import os as _os`）
    os_aliases: set[str] = {"os"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root_pkg = alias.name.split(".")[0]
                if root_pkg in FORBIDDEN_IMPORTS:
                    return False, "blocked", f"安全策略拦截：禁止导入高危模块 `{root_pkg}`"
                if root_pkg == "os":
                    os_aliases.add(alias.asname or "os")

        elif isinstance(node, ast.ImportFrom):
            module = (node.module or "").split(".")[0]
            if module in FORBIDDEN_IMPORTS:
                return False, "blocked", f"安全策略拦截：禁止从高危模块 `{module}` 导入"
            if module == "os":
                for alias in node.names:
                    if alias.name == "*" or alias.name in FORBIDDEN_OS_NAMES:
                        return False, "blocked", f"安全策略拦截：禁止从 `os` 导入 `{alias.name}`"

        elif isinstance(node, ast.Attribute):
            # 拦截 os.environ / os.system / os.remove 等属性访问
            if isinstance(node.value, ast.Name) and node.value.id in os_aliases:
                if node.attr in FORBIDDEN_OS_NAMES:
                    return False, "blocked", f"安全策略拦截：禁止访问 `{node.value.id}.{node.attr}`"

        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name):
                if node.func.id in FORBIDDEN_BUILTINS:
                    return False, "blocked", f"安全策略拦截：禁止调用 `{node.func.id}()`"
                if node.func.id in FORBIDDEN_CALL_ATTRS:
                    return False, "blocked", f"安全策略拦截：禁止调用危险函数 `{node.func.id}()`"
            elif isinstance(node.func, ast.Attribute):
                if node.func.attr in FORBIDDEN_CALL_ATTRS:
                    return False, "blocked", f"安全策略拦截：禁止调用危险方法 `.{node.func.attr}()`"

    return True, "", ""


def truncate_combined_output(
    stdout_bytes: bytes,
    stderr_bytes: bytes,
    max_bytes: int | None = None,
) -> tuple[str, str, bool]:
    """合并计算 stdout + stderr 字节长度，严格截断在 max_bytes（默认 16KB）内。"""
    limit = max_bytes if max_bytes is not None else int(getattr(app_config, "SANDBOX_MAX_OUTPUT_BYTES", 16384))
    out_raw = stdout_bytes or b""
    err_raw = stderr_bytes or b""
    total = len(out_raw) + len(err_raw)
    if total <= limit:
        return (
            out_raw.decode("utf-8", errors="replace"),
            err_raw.decode("utf-8", errors="replace"),
            False,
        )

    # 优先保留 stdout，再分配剩余预算给 stderr；若 stdout 已占满则留一点给 stderr
    if err_raw and limit >= 1024:
        err_cap = min(len(err_raw), max(512, limit // 4))
        out_cap = max(0, limit - err_cap)
        if len(out_raw) < out_cap:
            err_cap = min(len(err_raw), limit - len(out_raw))
            out_cap = len(out_raw)
    else:
        out_cap = min(len(out_raw), limit)
        err_cap = max(0, limit - out_cap)

    out_text = out_raw[:out_cap].decode("utf-8", errors="replace")
    err_text = err_raw[:err_cap].decode("utf-8", errors="replace")
    if len(out_raw) > out_cap:
        out_text += TRUNCATION_SUFFIX
    elif len(err_raw) > err_cap:
        err_text += TRUNCATION_SUFFIX
    return out_text, err_text, True


def build_docker_command(
    *,
    mode: str | None = None,
    docker_bin: str | None = None,
    image: str | None = None,
    container_name: str | None = None,
    memory_limit: str | None = None,
    cpus: str | None = None,
    pids_limit: int | None = None,
) -> list[str]:
    """构建带全量内核隔离参数的受控 Docker 执行命令。"""
    resolved_mode = (mode or getattr(app_config, "SANDBOX_MODE", "docker_run")).strip().lower()
    resolved_bin = (docker_bin or getattr(app_config, "SANDBOX_DOCKER_BIN", "docker")).strip() or "docker"
    resolved_image = (image or getattr(app_config, "SANDBOX_IMAGE", "zhixue-sandbox:latest")).strip()
    resolved_container = (container_name if container_name is not None else getattr(app_config, "SANDBOX_CONTAINER_NAME", "")).strip()
    resolved_mem = (memory_limit or getattr(app_config, "SANDBOX_MEMORY_LIMIT", "512m")).strip()
    resolved_cpus = str(cpus if cpus is not None else getattr(app_config, "SANDBOX_CPUS", "0.5")).strip()
    resolved_pids = int(pids_limit if pids_limit is not None else getattr(app_config, "SANDBOX_PIDS_LIMIT", 32))

    if resolved_mode == "container_exec" and resolved_container:
        return [
            resolved_bin, "exec", "-i",
            "--user=65534:65534",
            resolved_container,
            "python", "-I", "-u", "-",
        ]

    return [
        resolved_bin, "run", "--rm", "-i",
        "--network=none",
        "--read-only",
        "--tmpfs", "/tmp:rw,noexec,nosuid,size=16m",
        f"--memory={resolved_mem}",
        f"--memory-swap={resolved_mem}",
        f"--cpus={resolved_cpus}",
        f"--pids-limit={resolved_pids}",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--user=65534:65534",
        "-e", "PYTHONDONTWRITEBYTECODE=1",
        "-e", "HOME=/tmp",
        "-e", "MPLCONFIGDIR=/tmp",
        "-e", "OMP_NUM_THREADS=1",
        "-e", "TORCH_NUM_THREADS=1",
        resolved_image,
        "python", "-I", "-u", "-",
    ]


class CodeSandboxService:
    """受控隔离容器代码沙箱管理器。"""

    def __init__(self, executor: Optional[ContainerExecutorFn] = None) -> None:
        self._custom_executor = executor

    async def probe_health(self) -> dict:
        """探测 Docker 沙箱容器服务就绪度（供 /api/health/full 使用）。"""
        mode = getattr(app_config, "SANDBOX_MODE", "docker_run")
        image = getattr(app_config, "SANDBOX_IMAGE", "zhixue-sandbox:latest")
        container_name = getattr(app_config, "SANDBOX_CONTAINER_NAME", "")
        timeout_s = int(getattr(app_config, "SANDBOX_TIMEOUT_SECONDS", 5))
        memory_limit = getattr(app_config, "SANDBOX_MEMORY_LIMIT", "512m")
        docker_bin = getattr(app_config, "SANDBOX_DOCKER_BIN", "docker")

        base = {
            "mode": mode,
            "image": image,
            "container_name": container_name or None,
            "timeout_seconds": timeout_s,
            "memory_limit": memory_limit,
        }

        if self._custom_executor is not None:
            return {"status": "healthy", "available": True, "detail": "自定义容器执行器就绪", **base}

        if not shutil.which(docker_bin):
            return {
                "status": "degraded",
                "available": False,
                "detail": "宿主机未安装 Docker CLI，代码沙箱按诚实降级策略暂停执行",
                **base,
            }

        try:
            proc = await asyncio.create_subprocess_exec(
                docker_bin, "info", "--format", "{{.ServerVersion}}",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=2.5)
            if proc.returncode != 0:
                return {
                    "status": "degraded",
                    "available": False,
                    "detail": f"Docker 守护进程未运行：{(stderr or b'').decode('utf-8', errors='replace').strip()[:120]}",
                    **base,
                }
            server_ver = (stdout or b"").decode("utf-8", errors="replace").strip()

            if mode == "container_exec" and container_name:
                inspect_cmd = [docker_bin, "inspect", "-f", "{{.State.Running}}", container_name]
            else:
                inspect_cmd = [docker_bin, "image", "inspect", image]

            proc2 = await asyncio.create_subprocess_exec(
                *inspect_cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            out2, _ = await asyncio.wait_for(proc2.communicate(), timeout=2.5)
            ready = proc2.returncode == 0 and (
                mode != "container_exec"
                or (out2 or b"").decode("utf-8", errors="replace").strip().lower() == "true"
            )
            if not ready:
                target_label = f"容器 {container_name}" if (mode == "container_exec" and container_name) else f"镜像 {image}"
                return {
                    "status": "degraded",
                    "available": False,
                    "detail": f"Docker 已连接（v{server_ver}），但沙箱{target_label}尚未构建/启动",
                    **base,
                }

            return {
                "status": "healthy",
                "available": True,
                "detail": f"Docker 禁网只读沙箱就绪（v{server_ver}）",
                **base,
            }
        except Exception as exc:
            return {
                "status": "degraded",
                "available": False,
                "detail": f"探测 Docker 沙箱超时或不可用：{str(exc)[:120]}",
                **base,
            }

    async def _run_in_docker_container(self, code: str, timeout_s: int) -> SandboxExecutionRaw:
        """通过受控 Docker CLI 启动禁网只读容器执行用户代码。"""
        if self._custom_executor is not None:
            return await self._custom_executor(code, timeout_s)

        cmd = build_docker_command()
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            stdout_b, stderr_b = await asyncio.wait_for(
                proc.communicate(input=code.encode("utf-8")),
                timeout=timeout_s,
            )
            return SandboxExecutionRaw(
                returncode=proc.returncode if proc.returncode is not None else 1,
                stdout=stdout_b or b"",
                stderr=stderr_b or b"",
                timed_out=False,
            )
        except asyncio.TimeoutError:
            try:
                proc.kill()
                await proc.wait()
            except Exception:
                pass
            return SandboxExecutionRaw(
                returncode=-9,
                stdout=b"",
                stderr=f"执行超时：已超过 {timeout_s} 秒硬限制并强制终止隔离容器".encode("utf-8"),
                timed_out=True,
            )

    async def run(self, code: str, timeout: int | None = None) -> dict:
        """执行一段 Python 教学代码（AST 预检 → 容器就绪检查 → 隔离执行 → 截断）。"""
        t0 = time.perf_counter()
        max_timeout = int(getattr(app_config, "SANDBOX_TIMEOUT_SECONDS", 5))
        effective_timeout = max(1, min(int(timeout or max_timeout), max_timeout))

        # 1) 静态 AST 安全预检（永远先拦截明显危险调用）
        ok, err_kind, msg = ast_security_check(code)
        if not ok:
            duration_ms = int((time.perf_counter() - t0) * 1000)
            status = "blocked" if err_kind == "blocked" else "error"
            observability.record_sandbox_run(status, duration_ms)
            return {
                "status": status,
                "stdout": "",
                "stderr": msg,
                "duration_ms": duration_ms,
                "truncated": False,
            }

        # 2) 容器沙箱就绪探测（未就绪严格诚实降级，绝不在宿主机裸跑！）
        if self._custom_executor is None:
            health = await self.probe_health()
            if not health.get("available"):
                duration_ms = int((time.perf_counter() - t0) * 1000)
                observability.record_sandbox_run("sandbox_unavailable", duration_ms)
                return {
                    "status": "sandbox_unavailable",
                    "stdout": "",
                    "stderr": UNAVAILABLE_MSG,
                    "duration_ms": duration_ms,
                    "truncated": False,
                }

        # 3) 隔离容器执行 + 超时保护 + 输出 16KB 截断
        try:
            raw = await self._run_in_docker_container(code, effective_timeout)
        except FileNotFoundError:
            duration_ms = int((time.perf_counter() - t0) * 1000)
            observability.record_sandbox_run("sandbox_unavailable", duration_ms)
            return {
                "status": "sandbox_unavailable",
                "stdout": "",
                "stderr": UNAVAILABLE_MSG,
                "duration_ms": duration_ms,
                "truncated": False,
            }
        except Exception as exc:
            duration_ms = int((time.perf_counter() - t0) * 1000)
            observability.record_sandbox_run("error", duration_ms)
            return {
                "status": "error",
                "stdout": "",
                "stderr": f"沙箱调度异常：{str(exc)[:300]}",
                "duration_ms": duration_ms,
                "truncated": False,
            }

        duration_ms = int((time.perf_counter() - t0) * 1000)
        stdout_text, stderr_text, truncated = truncate_combined_output(raw.stdout, raw.stderr)

        if raw.timed_out:
            status = "timeout"
            if not stderr_text:
                stderr_text = f"执行超时：已超过 {effective_timeout} 秒硬限制并强制终止"
        elif raw.returncode == 0:
            status = "ok"
        else:
            status = "error"

        observability.record_sandbox_run(status, duration_ms)
        return {
            "status": status,
            "stdout": stdout_text,
            "stderr": stderr_text,
            "duration_ms": duration_ms,
            "truncated": truncated,
        }


code_sandbox = CodeSandboxService()
