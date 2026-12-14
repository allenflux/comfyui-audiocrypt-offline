# comfyui-audiocrypt · 接线图册

[返回节点索引](../README.md#catalog)

| 节点接线图 | 工作流 class_type | 必填 / 可选 | 输出类型 |
|:---|:---|---:|:---|
| [Audio Decrypt (Batch)](#node-1) | `AudioDecryptBatch` | 2 / 0 | `AUDIO` · `STRING` |
| [Audio Decrypt (File)](#node-2) | `AudioDecryptFromFile` | 2 / 0 | `AUDIO` · `STRING` |
| [Audio Decrypt (Path/URL)](#node-3) | `AudioDecryptFromPath` | 2 / 0 | `AUDIO` · `STRING` |
| [Audio Encrypt](#node-4) | `AudioEncrypt` | 4 / 4 | `STRING` |

<a name="node-1"></a>

### Audio Decrypt (Batch)

工作流标识 `AudioDecryptBatch`　·　菜单 `AudioCrypt`

```mermaid
flowchart LR
    N["Audio Decrypt (Batch)"]
    A["directory · STRING<br/>key · STRING"] -->|必填| N
    N -->|输出| Z["audios · AUDIO<br/>audio_paths · STRING"]
    style N fill:#ede9fe,stroke:#8b5cf6,color:#4c1d95
    style A fill:#e0f2fe,stroke:#0284c7,color:#0c4a6e
    style Z fill:#ccfbf1,stroke:#0d9488,color:#134e4a
```

| 方向 | 端口或参数 | 数据类型 | 说明或取值 |
|:---|:---|:---|:---|
| 必填 | `directory` | `STRING` | 文本 |
| 必填 | `key` | `STRING` | 文本 |
| 输出 1 | `audios` | `AUDIO` | 列表 |
| 输出 2 | `audio_paths` | `STRING` | 列表 |

<a name="node-2"></a>

### Audio Decrypt (File)

工作流标识 `AudioDecryptFromFile`　·　菜单 `AudioCrypt`

```mermaid
flowchart LR
    N["Audio Decrypt (File)"]
    A["encrypted_file · COMBO<br/>key · STRING"] -->|必填| N
    N -->|输出| Z["audio · AUDIO<br/>audio_path · STRING"]
    style N fill:#ede9fe,stroke:#8b5cf6,color:#4c1d95
    style A fill:#e0f2fe,stroke:#0284c7,color:#0c4a6e
    style Z fill:#ccfbf1,stroke:#0d9488,color:#134e4a
```

| 方向 | 端口或参数 | 数据类型 | 说明或取值 |
|:---|:---|:---|:---|
| 必填 | `encrypted_file` | `COMBO` | 下拉选项 |
| 必填 | `key` | `STRING` | 文本 |
| 输出 1 | `audio` | `AUDIO` | 音频 |
| 输出 2 | `audio_path` | `STRING` | 文本 |

<a name="node-3"></a>

### Audio Decrypt (Path/URL)

工作流标识 `AudioDecryptFromPath`　·　菜单 `AudioCrypt`

```mermaid
flowchart LR
    N["Audio Decrypt (Path/URL)"]
    A["url_or_path · STRING<br/>key · STRING"] -->|必填| N
    N -->|输出| Z["audio · AUDIO<br/>audio_path · STRING"]
    style N fill:#ede9fe,stroke:#8b5cf6,color:#4c1d95
    style A fill:#e0f2fe,stroke:#0284c7,color:#0c4a6e
    style Z fill:#ccfbf1,stroke:#0d9488,color:#134e4a
```

| 方向 | 端口或参数 | 数据类型 | 说明或取值 |
|:---|:---|:---|:---|
| 必填 | `url_or_path` | `STRING` | 文本 |
| 必填 | `key` | `STRING` | 文本 |
| 输出 1 | `audio` | `AUDIO` | 音频 |
| 输出 2 | `audio_path` | `STRING` | 文本 |

<a name="node-4"></a>

### Audio Encrypt

工作流标识 `AudioEncrypt`　·　菜单 `AudioCrypt`

```mermaid
flowchart LR
    N["Audio Encrypt"]
    A["audio · AUDIO<br/>encrypt · BOOLEAN<br/>key · STRING<br/>format · COMBO"] -->|必填| N
    B["algorithm · COMBO<br/>bitrate · COMBO<br/>filename_prefix · STRING<br/>subfolder · STRING"] -->|可选| N
    N -->|输出| Z["file_paths · STRING"]
    style N fill:#ede9fe,stroke:#8b5cf6,color:#4c1d95
    style A fill:#e0f2fe,stroke:#0284c7,color:#0c4a6e
    style B fill:#fef3c7,stroke:#d97706,color:#78350f
    style Z fill:#ccfbf1,stroke:#0d9488,color:#134e4a
```

| 方向 | 端口或参数 | 数据类型 | 说明或取值 |
|:---|:---|:---|:---|
| 必填 | `audio` | `AUDIO` | 音频 |
| 必填 | `encrypt` | `BOOLEAN` | 布尔值 |
| 必填 | `key` | `STRING` | 文本 |
| 必填 | `format` | `COMBO` | 下拉选项 |
| 可选 | `algorithm` | `COMBO` | 下拉选项 |
| 可选 | `bitrate` | `COMBO` | 下拉选项 |
| 可选 | `filename_prefix` | `STRING` | 文本 |
| 可选 | `subfolder` | `STRING` | 文本 |
| 输出 1 | `file_paths` | `STRING` | 列表 |

可作为工作流执行终点。

[返回节点索引](../README.md#catalog)
