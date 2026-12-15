# AudioCrypt

简体中文 · [English](README.en.md)

## 简介

将音频加密保存，按文件或路径解密后再接回音频处理流程。

**主要功能**

- 可选 AES-GCM 或 AES-CBC 加密
- 支持 FLAC、WAV、MP3 等音频格式
- 按文件、路径或批次解密录音

<details>
<summary>常用参数的可选值</summary>

- [Audio Encrypt](docs-cn/ports-01.md#node-4) · `algorithm`  
  `AES-GCM` · `AES-CBC`

</details>

<a name="catalog"></a>

[查看全部 4 个节点及接线图](docs-cn/nodes.md)

## 示例

<details>
<summary>加密保存配音文件</summary>

相关节点　[Audio Encrypt](docs-cn/ports-01.md#node-4)

![加密保存配音文件](docs-cn/art/workflow.svg)

![Audio Encrypt 接线图](docs-cn/art/node-004.svg)

</details>

## ComfyUI 工作流

在画布上添加 [Audio Encrypt](docs-cn/ports-01.md#node-4)。

选择音频格式和加密算法，设置密钥后取得加密文件路径。需要继续剪辑时，可按文件或路径解密，也可批量读取多段配音。

<a name="install"></a>

## 安装

先安装 [ComfyUI](https://github.com/Comfy-Org/ComfyUI) 和 `comfy-cli`，将 CLI 指向提供此版本的 Registry。

```bash
comfy node install comfyui-audiocrypt-offline@1.0.4 --mode local --no-deps --exit-on-fail
```

`--no-deps` 会跳过依赖安装，运行时使用镜像和包中已有的依赖。重启 ComfyUI 后，双击画布搜索 `Audio Encrypt`。

参考环境为 Linux x86_64、Python 3.12 和 ComfyUI 0.48.1。

---

[打包说明](PACKAGING.md)

<a name="original"></a>

<details>
<summary>展开查看原有文档、来源与版本说明</summary>

# comfyui-audiocrypt-offline

Offline-ready, memory-guarded ComfyUI custom node pack (`comfyui-audiocrypt`) prepared for air-gapped deployments and memory-bounded containers.

## Offline & Stability Hardening

- **Preflight RAM/VRAM OOM protection (`_offline_memory.py`)**: Guards large (`>= 64 MiB`) tensor allocations, concatenations, upscales, and batch repeats (`0` call sites) via ComfyUI `comfy.memory_management.check_cpu_allocation` (with cgroup v2/v1 fallback) and GPU free VRAM checks.
- **Zero startup/runtime pip installs**: Removed `install.py` / `requirements.txt` (`dependencies = []` in `pyproject.toml`) and neutralized `0` runtime pip call(s).
- **Offline-first model loading**: Enforced `local_files_only=True` on `0` HuggingFace loader/download call(s) (overridable via `COMFYUI_OFFLINE_ALLOW_DOWNLOAD=1`).
- **CPU-only & headless safety**: Guarded `0` `torch.cuda.empty_cache()` call(s) and `0` top-level `PromptServer.instance` reference(s).
- **Public sanitization**: 公开化元数据脱敏.
- **Built-in offline fallbacks**: none required.


</details>
