# 智学星球 · 禁网限额容器代码沙箱（Sandbox Runner）

用于安全执行课程 `code_case` 中的 Python / CPU 版 PyTorch / scikit-learn 教学代码。

## 构建镜像

```bash
docker build -t zhixue-sandbox:latest ./sandbox
```

## 安全隔离参数

- `--network=none`：彻底断网
- `--read-only` + `--tmpfs /tmp:rw,noexec,nosuid,size=16m`：只读根文件系统
- `--memory=512m --memory-swap=512m --cpus=0.5`：CPU 与内存硬限额
- `--pids-limit=32`：防 Fork 炸弹
- `--cap-drop=ALL --security-opt=no-new-privileges`：剥离全部 Linux Capabilities
- `--user=65534:65534`：低权限 `nobody` / `sandbox` 用户
- 5 秒硬超时 + 标准输出/错误合并 16KB 截断

## 诚实降级原则

若宿主机未安装或未启动 Docker 沙箱容器，后端 **绝不** 在宿主机裸跑 `exec()` 或无隔离 `subprocess`，而是明确返回 `status: "sandbox_unavailable"`。
