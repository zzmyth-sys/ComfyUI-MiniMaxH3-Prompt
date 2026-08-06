# ComfyUI-MiniMaxH3-Prompt

面向 Qwen3.5 系文本模型（如 `Qwen3.5-9B-Uncensored-HauhauCS-Aggressive-Q8_0`）的 ComfyUI 自定义节点：把用户粗糙的视频创意扩写成一条指令文本，让 LLM 按 MiniMax H3 官方规范输出可直接提交的完整视频提示词。

## 安装

把整个 `ComfyUI-MiniMaxH3-Prompt` 文件夹放入 `ComfyUI/custom_nodes` 目录，重启 ComfyUI 即可。

## 节点：MiniMax H3 Prompt Builder (Qwen3.5)

类别：`MiniMaxH3 Prompt`

### 输入

| 输入 | 类型 | 说明 |
|---|---|---|
| `mode` | 下拉选择 | 生成模式：1 文生视频 / 2 首帧生视频 / 3 尾帧生视频 / 4 首尾帧 / 5 全能参考 |
| `user_prompt` | 多行文本 | 用户原始视频创意 |
| `orientation` | 下拉选择 | 横屏 16:9 / 竖屏 9:16 |
| `duration` | Float | 视频时长（秒），自动就近取整并钳制到 4-15 秒整数 |
| `first_frame_desc`（可选） | 多行文本 | 首帧画面描述，仅模式 2/4 生效 |
| `last_frame_desc`（可选） | 多行文本 | 尾帧画面描述，仅模式 3/4 生效 |
| `reference_desc`（可选） | 多行文本 | 参考素材描述（按 图1/视频1/音频1 编号说明职责），仅模式 5 生效 |

### 输出

- `llm_prompt`：单条指令文本，接到 `Llama-cpp Instruct` 节点的 `custom_prompt` 输入即可。

### 五种模式的核心逻辑差异

| 模式 | 节点生成指令的侧重点 |
|---|---|
| 1 文生视频 | 纯文字，无参考素材；画幅必须明确写出；完整导演指令 |
| 2 首帧生视频 | 锁定首帧画面不变，描述从首帧延续的动作与运镜 |
| 3 尾帧生视频 | 动作自然收束到尾帧，时间轴终点与尾帧一致 |
| 4 首尾帧 | 在时长内从首帧过渡到尾帧，中间过程不得与首尾帧矛盾 |
| 5 全能参考 | 每份素材写明唯一职责与主次优先级，遵守图片/视频/音频数量与时长上限 |

### 对白与简洁性规范

- 对白按 MiniMax H3 官方格式写进分镜时间轴：稳定 ID `(S1)/(S2)` + `<d>[语言] 原文</d>`，例如 `[Shot 2] At 00:02.500, … (S1) 说道：<d>[Chinese] 想拍点特别的吗</d>`；原文逐字保留，同一句只出现一次，声音系统不写对白。
- 输出去冗余：禁止重复描述、形容词堆砌和填充式细节；单镜头 100-250 字，多镜头 300-600 字，总长不超过 2000 字符。

## 使用流程

`MiniMax H3 Prompt Builder` → `Llama-cpp Instruct`（加载 Qwen3.5 模型，chat handler 选 Qwen3.5）→ 模型输出的最终提示词与首尾帧/参考素材一起提交 MiniMax H3 API。

## 测试

```powershell
python tests/test_builder.py
```

测试覆盖五种模式的指令生成、对白格式与简洁性规则、节点接口，以及五种模式样例提示词对 MiniMax H3 官方限制的校验（时长、画幅、素材数量、字符数上限等）。
