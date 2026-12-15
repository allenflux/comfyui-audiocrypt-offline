# AudioCrypt · Node reference

[Node index](nodes.md)

| Node | Workflow ID (class_type) | Required / optional | Outputs |
|:---|:---|---:|:---|
| [Audio Decrypt (Batch)](#node-1) | `AudioDecryptBatch` | 2 / 0 | `AUDIO` · `STRING` |
| [Audio Decrypt (File)](#node-2) | `AudioDecryptFromFile` | 2 / 0 | `AUDIO` · `STRING` |
| [Audio Decrypt (Path/URL)](#node-3) | `AudioDecryptFromPath` | 2 / 0 | `AUDIO` · `STRING` |
| [Audio Encrypt](#node-4) | `AudioEncrypt` | 4 / 4 | `STRING` |

<a name="node-1"></a>

### Audio Decrypt (Batch)

Workflow ID `AudioDecryptBatch` · Menu `AudioCrypt`

![Audio Decrypt (Batch) · wiring diagram](../docs-cn/art/node-001.svg)

| Direction | Port or parameter | Type | Values or description |
|:---|:---|:---|:---|
| Required | `directory` | `STRING` | Text |
| Required | `key` | `STRING` | Text |
| Output 1 | `audios` | `AUDIO` | List |
| Output 2 | `audio_paths` | `STRING` | List |

<a name="node-2"></a>

### Audio Decrypt (File)

Workflow ID `AudioDecryptFromFile` · Menu `AudioCrypt`

![Audio Decrypt (File) · wiring diagram](../docs-cn/art/node-002.svg)

| Direction | Port or parameter | Type | Values or description |
|:---|:---|:---|:---|
| Required | `encrypted_file` | `COMBO` | Dropdown |
| Required | `key` | `STRING` | Text |
| Output 1 | `audio` | `AUDIO` | Audio |
| Output 2 | `audio_path` | `STRING` | Text |

<a name="node-3"></a>

### Audio Decrypt (Path/URL)

Workflow ID `AudioDecryptFromPath` · Menu `AudioCrypt`

![Audio Decrypt (Path/URL) · wiring diagram](../docs-cn/art/node-003.svg)

| Direction | Port or parameter | Type | Values or description |
|:---|:---|:---|:---|
| Required | `url_or_path` | `STRING` | Text |
| Required | `key` | `STRING` | Text |
| Output 1 | `audio` | `AUDIO` | Audio |
| Output 2 | `audio_path` | `STRING` | Text |

<a name="node-4"></a>

### Audio Encrypt

Workflow ID `AudioEncrypt` · Menu `AudioCrypt`

![Audio Encrypt · wiring diagram](../docs-cn/art/node-004.svg)

| Direction | Port or parameter | Type | Values or description |
|:---|:---|:---|:---|
| Required | `audio` | `AUDIO` | Audio |
| Required | `encrypt` | `BOOLEAN` | Boolean |
| Required | `key` | `STRING` | Text |
| Required | `format` | `COMBO` | Dropdown |
| Optional | `algorithm` | `COMBO` | Dropdown |
| Optional | `bitrate` | `COMBO` | Dropdown |
| Optional | `filename_prefix` | `STRING` | Text |
| Optional | `subfolder` | `STRING` | Text |
| Output 1 | `file_paths` | `STRING` | List |

This node can serve as a workflow output.

[Node index](nodes.md)
