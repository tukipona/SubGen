# SubGen - 高质量字幕生成工具

## 概述

SubGen 是一个基于 [VideoLingo](https://github.com/Huanshere/VideoLingo) 精简开发的高质量字幕生成工具。保留了核心的字幕生成功能，去除了配音相关组件，专注于提供精准的字幕识别和翻译服务。同时升级了依赖版本，完美支持 RTX 50 系显卡和最新的 CUDA/CuDNN 环境。

## 主要特性

- 🎙️ **基于 WhisperX 的词级精准语音识别**
- 📝 **结合 NLP 和 AI 的智能字幕分段**
- 📚 **自定义术语表 + AI 生成术语，确保翻译一致性**
- 🔄 **三步翻译-反思-适配流程，达到影院级翻译质量**
- ✅ **符合 Netflix 标准的单行字幕**
- 🚀 **命令行界面，支持批量处理**
- 📝 **详细日志记录，支持断点续传**
- 🎯 **RTX 50 系显卡优化支持**

## 语言支持

**输入语言支持：**

🇺🇸 English | 🇷🇺 Russian | 🇫🇷 French | 🇩🇪 German | 🇮🇹 Italian | 🇪🇸 Spanish | 🇯🇵 Japanese | 🇨🇳 Chinese*

> *中文使用独立的标点增强 Whisper 模型

翻译支持所有语言

## 系统要求

- Python 3.10-3.12
- CUDA ≥ 12.3 （在 12.8 测试）
- CuDNN 9
- Windows/Linux/macOS
- FFmpeg （用于音视频处理）

## 安装指南

**注意：** FFmpeg 是必需的，请通过包管理器安装：
>
> - Windows: `choco install ffmpeg` （通过 [Chocolatey](https://chocolatey.org/))
> - macOS: `brew install ffmpeg` （通过 [Homebrew](https://brew.sh/))
> - Linux: `sudo apt install ffmpeg` (Debian/Ubuntu)

**注意：** 对于使用 NVIDIA GPU 的 Windows 用户，请在安装前完成以下步骤：
>
> 1. 安装 [CUDA Toolkit 12.8](https://developer.nvidia.com/cuda-12-8-0-download-archive)
> 2. 安装 [CUDNN 9](https://developer.nvidia.com/cudnn)
> 3. 重启计算机

1. **克隆仓库**

   ```bash
   git clone https://github.com/tukipona/SubGen.git
   cd SubGen
   ```

2. **安装 uv （推荐的包管理器）**

   ```bash
   pip install uv
   ```

3. **创建虚拟环境并安装依赖**

   ```bash
   uv sync
   ```

4. **配置设置**

   ```bash
   cp config.example.yaml config.yaml
   # 编辑 config.yaml 文件，设置 API 密钥和其他参数
   ```

5. **模型下载 （首次运行时自动下载）**
   - Whisper 模型：下载到 `models/whisper_models/`
   - Spacy NLP 模型：下载到 `models/spacy_models/`  
   - 语音对齐模型：下载到 `models/alignment_models/`

## 使用方法

1. **将视频或音频文件放入 `input/` 目录**

2. **运行主程序**

   ```bash
   uv run main.py
   ```

3. **交互式配置**
   程序会引导您完成以下配置：
   - 选择输入文件
   - 设置源语言和目标语言
   - 选择是否启用翻译
   - 配置其他高级选项

4. **处理流程**
   程序将自动执行以下步骤：
   - Step 1: 语音识别 (ASR)
   - Step 2: NLP 分句和语义分割
   - Step 3: 内容总结和翻译
   - Step 4: 字幕分割优化
   - Step 5: 时间戳对齐
   - Step 6: 清理和归档
  你也可以自行分步执行

5. **输出结果**
   - 原文字幕：`output/src.srt`
   - 翻译字幕：`output/trans.srt` （如果启用翻译）
   - 双语字幕：`output/src_trans.srt` 和 `output/trans_src.srt` （如果启用翻译）

## API 配置

SubGen 支持 OpenAI 兼容格式的 API：

```yaml
api:
  key: 'your-api-key'
  base_url: 'https://api.openai.com/v1'  # 或其他兼容 API 端点
  model: 'gpt-4'
```

## 高级配置

详细配置选项请参考 `config.yaml`：

- **字幕长度控制**：`subtitle.max_length`
- **翻译质量设置**：`reflect_translate`
- **并发数控制**：`max_workers`

## 当前限制

1. **背景音乐较大的视频可能影响识别效果**，因为 WhisperX 使用 wav2vec 模型进行对齐。

2. **使用较弱的模型可能导致处理错误**，这是由于对响应的严格 JSON 格式要求。如果出现此错误，请并使用不同的 LLM 重试。

3. **多语言视频转录识别只会保留主要语言**，因为 WhisperX 在强制对齐词级字幕时使用单一语言的专用模型。

## 许可证

本项目基于 Apache 2.0 许可证。特别感谢以下开源项目：

- [VideoLingo](https://github.com/Huanshere/VideoLingo) - 原始项目基础
- [WhisperX](https://github.com/m-bain/whisperX) - 语音识别
- [Spacy](https://github.com/explosion/spaCy) - 自然语言处理
