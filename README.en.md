# AudioCrypt

[简体中文](README.md) · English

## About

Save encrypted audio files and decrypt individual recordings or batches for further processing.

**Features**

- Choose AES-GCM or AES-CBC encryption
- Save recordings as FLAC, WAV, MP3 and other formats
- Decrypt recordings by file, path or batch

<details>
<summary>Supported options for common parameters</summary>

- [Audio Encrypt](docs-en/ports-01.md#node-4) · `algorithm`  
  `AES-GCM` · `AES-CBC`

</details>

<a name="catalog"></a>

[Browse all 4 nodes and wiring diagrams](docs-en/nodes.md)

## Examples

<details>
<summary>Encrypt a voice recording</summary>

Nodes · [Audio Encrypt](docs-en/ports-01.md#node-4)

![Encrypt a voice recording (Chinese diagram)](docs-cn/art/workflow.svg)

![Audio Encrypt wiring diagram](docs-cn/art/node-004.svg)

</details>

## ComfyUI workflow

Start with [Audio Encrypt](docs-en/ports-01.md#node-4).

1. Connect the voice recording.
2. Choose a format and encryption algorithm.
3. Set the key and encrypt.
4. Get the encrypted file path.

<a name="install"></a>

## Installation

Install [ComfyUI](https://github.com/Comfy-Org/ComfyUI) and `comfy-cli`, then configure the CLI to use the registry that hosts this version.

```bash
comfy node install comfyui-audiocrypt-offline@1.0.4 --mode local --no-deps --exit-on-fail
```

`--no-deps` skips dependency installation. The package uses the libraries in the image and the bundle. Restart ComfyUI, double-click the canvas and search for `Audio Encrypt`.

Reference environment · Linux x86_64 · Python 3.12 · ComfyUI 0.48.1

---

[Packaging](PACKAGING.md) · [Original documentation](README.md#original)
