# 智学星球 · 禁网只读限额代码沙箱镜像
# 原生支持 CPU 版 PyTorch / scikit-learn / numpy / pandas，严禁联网与提权

FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOME=/tmp \
    MPLCONFIGDIR=/tmp \
    OMP_NUM_THREADS=1 \
    MKL_NUM_THREADS=1 \
    OPENBLAS_NUM_THREADS=1 \
    TORCH_NUM_THREADS=1

# 仅安装教学实操必需的 CPU 科学计算与深度学习库，精简镜像体积
RUN pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu \
        torch \
    && pip install --no-cache-dir \
        numpy \
        pandas \
        scikit-learn \
    && rm -rf /root/.cache/pip

# 创建无家目录写权限、无登录 Shell 的低权限 sandbox 用户（UID/GID 65534 / nobody）
RUN getent group 65534 >/dev/null || groupadd -g 65534 sandbox \
    && getent passwd 65534 >/dev/null || useradd -u 65534 -g 65534 -M -s /usr/sbin/nologin sandbox \
    && mkdir -p /workspace && chmod 0555 /workspace

WORKDIR /workspace
USER 65534:65534

CMD ["python", "-I", "-u", "-"]
