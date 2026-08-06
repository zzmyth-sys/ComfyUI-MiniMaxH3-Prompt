# -*- coding: utf-8 -*-
"""MiniMax H3 多模式提示词构建逻辑（纯 Python，无 ComfyUI 依赖，便于单测）。

根据生成模式（文生视频 / 首帧 / 尾帧 / 首尾帧 / 全能参考）生成不同的
"扩写 + 规范化"指令，供 Qwen3.5 系文本模型产出最终提交 MiniMax H3 的视频提示词。

约束依据（MiniMax H3 官方能力边界）：
- 时长只接受 4-15 秒整数，时间轴必须完整覆盖且不越界、不倒序；
- 文生视频必须明确画幅（16:9 / 9:16），禁止 adaptive；
- 首尾帧入口最多 2 张图片，单张 256-5760 像素、宽高比 2:5-5:2；
- 多模态参考：图片最多 9 张；视频最多 3 段、每段 2-15 秒且合计不超过 15 秒；
  音频最多 3 段、每段 2-15 秒且合计不超过 15 秒；全部素材合计不超过 12 个；
  音频不能单独作为参考；
- 对白按官方规范写进分镜时间轴：稳定 ID (S1)/(S2) + <d>[语言] 原文。</d>，
  逐字保留、同一句只出现一次，声音系统不写对白；
- 提示词不超过 7000 字符，单镜头 100-400 字、多镜头 400-1400 字；
- 输出必须简洁去冗余：禁止重复描述、形容词堆砌和填充式细节，总长不超过 2000 字符；
- 输出必须是可直接提交的完整导演指令，禁止占位表述与过程说明。
"""

from __future__ import annotations

MINIMAX_H3_MIN_DURATION = 4
MINIMAX_H3_MAX_DURATION = 15
MINIMAX_H3_MAX_PROMPT_CHARS = 7000

MODE_KEYS = (
    "text-to-video",
    "first-frame",
    "last-frame",
    "first-last-frame",
    "reference",
)

MODE_LABELS = {
    "text-to-video": "文生视频",
    "first-frame": "首帧生视频",
    "last-frame": "尾帧生视频",
    "first-last-frame": "首尾帧",
    "reference": "全能参考",
}

MODE_RULES = {
    "text-to-video": (
        "- 纯文字文生视频：不涉及任何参考图片、视频或音频。\n"
        "- 画幅必须明确写出，禁止使用 adaptive。\n"
        "- 提示词必须是完整的导演指令：先定主体与场景，再安排动作、镜头、光线、声音与结尾落点。"
    ),
    "first-frame": (
        "- 首帧图片由用户在 MiniMax H3 接口中单独上传，锁定视频的第一帧画面（首尾帧入口最多 2 张图片，单张 256-5760 像素、宽高比 2:5-5:2）。\n"
        "- 提示词描述\u201c从这张首帧开始\u201d之后的内容：首帧中的主体、场景、光线与构图保持不变，再写清从首帧延续展开的动作、运镜与状态变化。\n"
        "- 生成画面与首帧之间的人物身份、服装、场景和光线必须严格一致，禁止出现与首帧冲突的内容。"
    ),
    "last-frame": (
        "- 尾帧图片由用户在 MiniMax H3 接口中单独上传，锁定视频的最后一帧画面（首尾帧入口最多 2 张图片，单张 256-5760 像素、宽高比 2:5-5:2）。\n"
        "- 提示词描述\u201c最终到达这张尾帧\u201d的过程：动作、运镜与状态变化必须自然收束到尾帧画面，时间轴终点与尾帧完全一致。\n"
        "- 生成画面与尾帧之间的人物身份、服装、场景和光线必须严格一致，禁止出现与尾帧冲突的内容。"
    ),
    "first-last-frame": (
        "- 首帧和尾帧图片由用户在 MiniMax H3 接口中单独上传，分别锁定视频的起点与终点（最多 2 张图片，单张 256-5760 像素、宽高比 2:5-5:2）。\n"
        "- 提示词必须描述从首帧到尾帧的完整变化过程：动作顺序、镜头调度与状态演变在时长内从首帧画面过渡到尾帧画面。\n"
        "- 中间过程不得引入与首尾帧矛盾的人物、场景、服装、光线或机位。"
    ),
    "reference": (
        "- 参考素材由用户在 MiniMax H3 接口中单独上传：图片最多 9 张；视频最多 3 段、每段 2-15 秒且合计不超过 15 秒；音频最多 3 段、每段 2-15 秒且合计不超过 15 秒；全部素材合计不超过 12 个；音频不能单独作为参考。\n"
        "- 提示词必须为每份素材写明唯一职责：人物身份、产品外形、场景与风格、动作与运镜、剪辑节奏、声音或音乐节拍；多素材时写明主次优先级和冲突处理方式。\n"
        "- 不允许两份素材竞争同一个核心身份；确需融合时说明以哪份为准。"
    ),
}

def normalize_duration(duration: float | int) -> int:
    """把 float 时长就近取整（四舍五入、远离零）并钳制到 MiniMax H3 合法区间。"""
    value = float(duration)
    value = min(max(value, MINIMAX_H3_MIN_DURATION), MINIMAX_H3_MAX_DURATION)
    return int(value + 0.5)


def ratio_from_orientation(orientation: str) -> str:
    """把横竖屏选择映射为 MiniMax H3 要求的明确画幅。"""
    label = (orientation or "").strip().lower()
    if "9:16" in label or "vertical" in label or "竖" in label:
        return "9:16"
    return "16:9"


def _common_rules(duration_sec: int) -> str:
    return (
        "1. 成片定义：第一句用一句话写清核心概念、整体气质、时长与画幅。\n"
        "2. 主体锁定：把主体写成可观察的硬特征。人物写年龄、脸、发型、体型、服装；产品写轮廓、部件数量、材质、标签、颜色。禁止\"保持一致\"\"很漂亮\"这类空话。\n"
        f"3. 动作与时间：按时间轴写清动作顺序、空间关系、速度与停顿，动作数量必须能在 {duration_sec} 秒内完成。单镜头用\"起始构图→主动作→相机反应→状态变化→结束构图\"的连续链条；多镜头按时间段分段，每段只保留一个主要动作，转场写清触发物和切换时刻。\n"
        "4. 镜头语言：写清景别、机位、构图、运镜、对焦和切镜。用\"镜头跟随\"\"微距贴近\"\"遮挡最满时切到下一场景\"这类可执行表达；禁止\"电影感\"\"炫酷转场\"等空泛词；固定机位、手持、环绕等要求不得互相冲突。\n"
        "5. 视觉系统：写清场景、光线方向与色温、色彩基调、材质和画面质感。\n"
        "6. 对白（官方格式）：对白必须写进分镜的镜头描述并标注时间点，例如 [Shot 2] At 00:02.500, … (S1) 说道：<d>[Chinese] 想拍点特别的吗</d>。说话人用稳定 ID (S1)/(S2)，首次出现时在标签外一句话写明身份与音色；<d> 内只放语言标签和用户原文，逐字保留（含标点），禁止改写或新增；原文没有对白则不写；同一句台词只出现一次；声音系统不得包含对白。\n"
        "7. 声音系统：环境声、动作音效、背景音乐各一句带过，无则写\"无\"；背景音乐写风格与节奏；不得包含或重复对白。\n"
        "8. 去冗余：只写必要信息，禁止重复描述、形容词堆砌、填充式细节；单镜头 100-250 字，多镜头 300-600 字，总长不超过 2000 字符。\n"
        "9. 输出格式：只输出最终提示词本身。禁止开场白、解释、标题、编号列表、代码块或占位表述（如\"可自行补充\"\"参考类似案例\"）。"
    )


def build_llm_instruction(
    user_prompt: str,
    orientation: str,
    duration: float | int,
    mode: str = "text-to-video",
    first_frame_desc: str = "",
    last_frame_desc: str = "",
    reference_desc: str = "",
) -> str:
    """生成发给 Qwen 系模型的扩写 + 规范化指令（Aggressive 风格，模式相关）。"""
    if mode not in MODE_LABELS:
        raise ValueError(f"未知模式: \"{mode}\"，可选: {', '.join(MODE_KEYS)}")

    ratio = ratio_from_orientation(orientation)
    duration_sec = normalize_duration(duration)
    prompt_text = user_prompt.strip()

    extra = []
    if mode in ("first-frame", "first-last-frame") and first_frame_desc.strip():
        extra.append("# 首帧描述（用户提供，必须严格遵守）\n" + first_frame_desc.strip())
    if mode in ("last-frame", "first-last-frame") and last_frame_desc.strip():
        extra.append("# 尾帧描述（用户提供，必须严格遵守）\n" + last_frame_desc.strip())
    if mode == "reference" and reference_desc.strip():
        extra.append("# 参考素材描述（用户提供，必须按编号逐一落实）\n" + reference_desc.strip())

    sections = [
        "你是视频提示词输出机器，专门为 MiniMax H3 服务。你说话直接、斩钉截铁，不做任何解释，不输出思考过程，不输出与提示词无关的内容。",
        "# 任务\n把用户原始提示词扩写并规范化为一条可以直接提交 MiniMax H3 的完整视频提示词。",
        f"# 生成模式\n{MODE_LABELS[mode]}",
    ]
    if prompt_text:
        sections.append(f"# 用户原始提示词\n{prompt_text}")
    sections.append(
        "# 硬性参数（必须遵守，不许商量）\n"
        f"- 画幅：{ratio}\n"
        f"- 时长：{duration_sec} 秒（MiniMax H3 只接受 4-15 秒整数，时间轴必须完整覆盖该时长，不越界、不倒序）\n"
        "- 输出语言：与用户原始提示词保持一致"
    )
    sections.append(f"# 本模式规则\n{MODE_RULES[mode]}")
    if extra:
        sections.append("\n\n".join(extra))
    sections.append("# 规范化规则（逐条强制执行）\n" + _common_rules(duration_sec))
    sections.append("现在，开始扩写和规范化。")
    return "\n\n".join(sections)
