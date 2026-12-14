# AudioCrypt · 接线图册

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

![Audio Decrypt (Batch) · 接线图](art/node-001.svg)

| 方向 | 端口或参数 | 数据类型 | 说明或取值 |
|:---|:---|:---|:---|
| 必填 | `directory` | `STRING` | 文本 |
| 必填 | `key` | `STRING` | 文本 |
| 输出 1 | `audios` | `AUDIO` | 列表 |
| 输出 2 | `audio_paths` | `STRING` | 列表 |

<a name="node-2"></a>

### Audio Decrypt (File)

工作流标识 `AudioDecryptFromFile`　·　菜单 `AudioCrypt`

![Audio Decrypt (File) · 接线图](art/node-002.svg)

| 方向 | 端口或参数 | 数据类型 | 说明或取值 |
|:---|:---|:---|:---|
| 必填 | `encrypted_file` | `COMBO` | 下拉选项 |
| 必填 | `key` | `STRING` | 文本 |
| 输出 1 | `audio` | `AUDIO` | 音频 |
| 输出 2 | `audio_path` | `STRING` | 文本 |

<a name="node-3"></a>

### Audio Decrypt (Path/URL)

工作流标识 `AudioDecryptFromPath`　·　菜单 `AudioCrypt`

![Audio Decrypt (Path/URL) · 接线图](art/node-003.svg)

| 方向 | 端口或参数 | 数据类型 | 说明或取值 |
|:---|:---|:---|:---|
| 必填 | `url_or_path` | `STRING` | 文本 |
| 必填 | `key` | `STRING` | 文本 |
| 输出 1 | `audio` | `AUDIO` | 音频 |
| 输出 2 | `audio_path` | `STRING` | 文本 |

<a name="node-4"></a>

### Audio Encrypt

工作流标识 `AudioEncrypt`　·　菜单 `AudioCrypt`

![Audio Encrypt · 接线图](art/node-004.svg)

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
