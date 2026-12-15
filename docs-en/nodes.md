# AudioCrypt · Node index

[Back to README](../README.en.md) · [简体中文](../docs-cn/nodes.md)

Nodes are grouped by ComfyUI menu. Select a node for its wiring diagram, parameters and outputs. Use the exact `class_type` in API workflows.

Solid lines indicate required inputs and outputs. Dashed lines indicate optional inputs. Diagrams show up to four ports per group. The tables list every port in order.

<a name="group-1"></a>

### AudioCrypt

| Node | Workflow ID (class_type) | Required / optional | Outputs |
|:---|:---|---:|:---|
| [Audio Decrypt (Batch)](ports-01.md#node-1) | `AudioDecryptBatch` | 2 / 0 | `AUDIO` · `STRING` |
| [Audio Decrypt (File)](ports-01.md#node-2) | `AudioDecryptFromFile` | 2 / 0 | `AUDIO` · `STRING` |
| [Audio Decrypt (Path/URL)](ports-01.md#node-3) | `AudioDecryptFromPath` | 2 / 0 | `AUDIO` · `STRING` |
| [Audio Encrypt](ports-01.md#node-4) | `AudioEncrypt` | 4 / 4 | `STRING` |
