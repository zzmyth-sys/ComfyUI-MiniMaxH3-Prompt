# -*- coding: utf-8 -*-
"""MiniMax H3 Prompt Builder 单元测试 + 五种模式的官方限制校验。"""

import pathlib
import shutil
import subprocess
import sys
import tempfile
import types

PACKAGE_ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PACKAGE_ROOT))

# 以包形式加载节点，模拟 ComfyUI 的加载方式（目录名含连字符，不能直接 import）
_pkg = types.ModuleType("minimax_h3_prompt")
_pkg.__path__ = [str(PACKAGE_ROOT)]
sys.modules.setdefault("minimax_h3_prompt", _pkg)

from support.prompt_builder import (  # noqa: E402
    MODE_KEYS,
    MODE_LABELS,
    build_llm_instruction,
    normalize_duration,
    ratio_from_orientation,
)


def test_normalize_duration():
    assert normalize_duration(5.0) == 5
    assert normalize_duration(4.5) == 5
    assert normalize_duration(15.7) == 15
    assert normalize_duration(2.3) == 4


def test_ratio_from_orientation():
    assert ratio_from_orientation("horizontal (16:9)") == "16:9"
    assert ratio_from_orientation("vertical (9:16)") == "9:16"
    assert ratio_from_orientation("竖屏") == "9:16"


def test_mode_specific_logic():
    first = "首帧：橘猫趴在窗台特写"
    last = "尾帧：橘猫端坐抬头看镜头"
    ref = "图1：橘猫身份与毛色；视频1：雨滴滑落动作；音频1：环境雨声"

    for mode in MODE_KEYS:
        out = build_llm_instruction(
            "一只橘猫在雨天窗台打盹", "vertical (9:16)", 4.5, mode, first, last, ref
        )
        assert MODE_LABELS[mode] in out, mode
        assert "9:16" in out and "5 秒" in out, mode
        assert "# 本模式规则" in out and "# 规范化规则" in out, mode

        has_first = "# 首帧描述" in out
        has_last = "# 尾帧描述" in out
        has_ref = "# 参考素材描述" in out

        assert has_first == (mode in ("first-frame", "first-last-frame")), mode
        assert has_last == (mode in ("last-frame", "first-last-frame")), mode
        assert has_ref == (mode == "reference"), mode


def test_dialogue_format_rule():
    """对白按官方规范：写进分镜时间轴 + <d> 标签 + 稳定 ID + 一句一次 + 声音系统不写对白。"""
    for mode in MODE_KEYS:
        out = build_llm_instruction(
            "两个角色对话：女子说下雨了，男子回答我们走吧。", "horizontal (16:9)", 6.0, mode
        )
        assert "(S1)" in out and "(S2)" in out, mode
        assert "<d>[Chinese] 想拍点特别的吗</d>" in out, mode
        assert "对白必须写进分镜的镜头描述" in out, mode
        assert "同一句台词只出现一次" in out, mode
        assert "声音系统不得包含对白" in out, mode


def test_conciseness_rule():
    for mode in MODE_KEYS:
        out = build_llm_instruction("测试", "horizontal (16:9)", 5.0, mode)
        assert "去冗余" in out, mode
        assert "禁止重复描述" in out, mode
        assert "总长不超过 2000 字符" in out, mode


def test_node_interface():
    from minimax_h3_prompt.nodes import MiniMaxH3PromptBuilder

    types = MiniMaxH3PromptBuilder.INPUT_TYPES()
    assert set(types["required"]) == {"mode", "user_prompt", "orientation", "duration"}
    assert set(types["optional"]) == {"first_frame_desc", "last_frame_desc", "reference_desc"}
    assert types["required"]["user_prompt"][0] == "STRING"
    assert types["required"]["duration"][0] == "FLOAT"
    assert MiniMaxH3PromptBuilder.RETURN_TYPES == ("STRING",)

    node = MiniMaxH3PromptBuilder()
    (out,) = node.build("text-to-video", "一只橘猫", "horizontal (16:9)", 5.0)
    assert "文生视频" in out and "16:9" in out

    try:
        node.build("text-to-video", "   ", "horizontal (16:9)", 5.0)
        raise AssertionError("空提示词应报错")
    except ValueError:
        pass

    # 全能参考模式下允许只用素材描述
    (out,) = node.build("reference", "", "horizontal (16:9)", 6.0, reference_desc="图1：产品")
    assert "全能参考" in out and "图1：产品" in out


def test_h3_validation_samples():
    validator = pathlib.Path(
        r"C:/Users/31655/.agents/skills/minimax-h3-video-prompt/scripts/validate_h3_prompt.py"
    )
    if not validator.is_file():
        print("SKIP: 未找到 MiniMax H3 校验脚本")
        return

    samples = [
        (
            "text-to-video",
            "16:9 画幅，5 秒文生视频。一只橘色短毛猫趴在雨天的窗台上，镜头从窗外以眼平视角缓慢推近。"
            "雨滴沿玻璃滑落，汇聚到猫尾巴尖坠下。青灰色散射光下玻璃水珠折射微光。"
            "环境声为细雨声与远处车流，结尾雨滴坠落的瞬间猫耳轻动，镜头定格于猫的侧脸。",
            ["--mode", "text-to-video", "--duration", "5", "--ratio", "16:9"],
        ),
        (
            "first-frame",
            "16:9 画幅，5 秒。首帧为橘猫趴在窗台的特写，从该画面开始：镜头保持眼平并缓慢向右平移，"
            "猫耳随雨声轻动，雨滴沿玻璃滑落，光线、构图与首帧保持一致，结尾镜头定格在猫微微睁眼的侧脸。",
            ["--mode", "first-last-frame", "--duration", "5", "--ratio", "16:9",
             "--first-frame", "--images", "1"],
        ),
        (
            "last-frame",
            "9:16 画幅，5 秒。画面最终到达尾帧：橘猫端坐在窗台、抬头看向镜头。"
            "前段猫从蜷缩中缓缓起身伸懒腰，镜头从猫爪特写缓慢上移，雨滴沿玻璃滑落，"
            "光线为青灰色散射光，结尾猫的坐姿、神态与尾帧完全一致。",
            ["--mode", "first-last-frame", "--duration", "5", "--ratio", "9:16",
             "--last-frame", "--images", "1"],
        ),
        (
            "first-last-frame",
            "9:16 画幅，5 秒。首帧为橘猫蜷缩打盹，尾帧为橘猫端坐抬头看镜头。"
            "视频在时长内从首帧过渡到尾帧：猫缓缓起身、伸懒腰后端坐，镜头从特写缓慢拉开至全身，"
            "雨滴沿玻璃滑落，光线与场景全程一致，最终姿态与尾帧完全吻合。",
            ["--mode", "first-last-frame", "--duration", "5", "--ratio", "9:16",
             "--first-frame", "--last-frame", "--images", "2"],
        ),
        (
            "reference",
            "16:9 画幅，6 秒。图1严格负责橘猫身份与毛色，视频1负责雨滴滑落的动作与镜头节奏，"
            "音频1负责环境雨声。画面：橘猫在窗台伸懒腰，镜头从猫爪特写拉至全身，雨滴沿玻璃滑落，"
            "光线为青灰色散射光；结尾猫回头看向镜头，雨声渐弱，定格猫眼特写。",
            ["--mode", "reference-to-video", "--duration", "6", "--ratio", "16:9",
             "--images", "1", "--videos", "1", "--audios", "1",
             "--video-durations", "6", "--audio-durations", "6"],
        ),
    ]

    paths = []
    try:
        for name, text, args in samples:
            path = PACKAGE_ROOT / "tests" / f"_{name}_sample.txt"
            path.write_text(text, encoding="utf-8")
            paths.append(path)
            result = subprocess.run(
                [sys.executable, str(validator), "--input", str(path), *args],
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            assert result.returncode == 0, f"{name} 校验失败:\n{result.stdout}\n{result.stderr}"
            assert "PASS" in result.stdout, name
            print(f"PASS: {name}（{len(text)} 字符）")
    finally:
        for path in paths:
            path.unlink(missing_ok=True)


if __name__ == "__main__":
    test_normalize_duration()
    test_ratio_from_orientation()
    test_mode_specific_logic()
    test_dialogue_format_rule()
    test_conciseness_rule()
    test_node_interface()
    test_h3_validation_samples()
    print("ALL TESTS PASSED")
