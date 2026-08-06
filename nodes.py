# -*- coding: utf-8 -*-
"""MiniMax H3 Prompt Builder — 独立自定义节点。"""

from .support.prompt_builder import MODE_KEYS, build_llm_instruction


class MiniMaxH3PromptBuilder:
    @classmethod
    def INPUT_TYPES(s):
        return {
            "required": {
                "mode": (
                    list(MODE_KEYS),
                    {
                        "default": "text-to-video",
                        "tooltip": "生成模式：1 文生视频 / 2 首帧生视频 / 3 尾帧生视频 / 4 首尾帧 / 5 全能参考",
                    },
                ),
                "user_prompt": ("STRING", {
                    "default": "",
                    "multiline": True,
                    "placeholder": "输入你的视频创意，一句话或一段描述均可…",
                    "tooltip": "用户原始提示词，将由 Qwen 模型按 MiniMax H3 规范扩写并规范化。",
                }),
                "orientation": (["horizontal (16:9)", "vertical (9:16)"], {
                    "default": "horizontal (16:9)",
                    "tooltip": "横屏 16:9 或竖屏 9:16 视频。",
                }),
                "duration": ("FLOAT", {
                    "default": 5.0,
                    "min": 4.0,
                    "max": 15.0,
                    "step": 0.5,
                    "tooltip": "目标视频时长（秒）。MiniMax H3 只接受 4-15 秒整数，非整数会被就近取整。",
                }),
            },
            "optional": {
                "first_frame_desc": ("STRING", {
                    "multiline": True,
                    "default": "",
                    "tooltip": "首帧画面描述，仅「首帧生视频 / 首尾帧」模式生效；实际首帧图片需另行上传给 MiniMax H3。",
                }),
                "last_frame_desc": ("STRING", {
                    "multiline": True,
                    "default": "",
                    "tooltip": "尾帧画面描述，仅「尾帧生视频 / 首尾帧」模式生效。",
                }),
                "reference_desc": ("STRING", {
                    "multiline": True,
                    "default": "",
                    "tooltip": "参考素材描述（按 图1/视频1/音频1 编号说明各自职责），仅「全能参考」模式生效。",
                }),
            },
        }

    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("llm_prompt",)
    FUNCTION = "build"
    CATEGORY = "MiniMaxH3 Prompt"

    def build(
        self,
        mode,
        user_prompt,
        orientation,
        duration,
        first_frame_desc="",
        last_frame_desc="",
        reference_desc="",
    ):
        if not user_prompt.strip() and not (mode == "reference" and reference_desc.strip()):
            raise ValueError("用户提示词不能为空！")
        return (build_llm_instruction(
            user_prompt,
            orientation,
            duration,
            mode,
            first_frame_desc,
            last_frame_desc,
            reference_desc,
        ),)


NODE_CLASS_MAPPINGS = {
    "MiniMaxH3PromptBuilder": MiniMaxH3PromptBuilder,
}

NODE_DISPLAY_NAME_MAPPINGS = {
    "MiniMaxH3PromptBuilder": "MiniMax H3 Prompt Builder (Qwen3.5)",
}
