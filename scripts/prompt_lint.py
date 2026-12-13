#!/usr/bin/env python3
"""H5 课件提示词静态质检：只检查结构与冲突，不替代教学、科学和平台实测。"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any


OFFLINE_RE = re.compile(r"完全离线|无需联网|不依赖网络|离线双击|离线可运行|离线使用")
PRIVACY_RE = re.compile(r"隐私|个人信息|数据最小化|脱敏|敏感数据|数据合规")
BACKEND_RE = re.compile(
    r"自建.{0,6}后端|需要.{0,6}后端|需.{0,6}后端|搭建.{0,6}后端|"
    r"接受.{0,6}部署|自行部署|选择部署|同意部署|进行部署|使用.{0,6}(?:服务器|数据库)|"
    r"接入.{0,6}数据库|采用.{0,6}(?:后端|服务器)"
)
PLATFORM_ALTERNATIVE_RE = re.compile(r"(?:飞象|星光).{0,12}(替代|方案|改用|推荐|优先)|(?:替代|改用|推荐|优先).{0,12}(?:飞象|星光)")
CAPABILITY_LIMIT_RE = re.compile(
    r"无后端|不接受部署|不要部署|不部署|无需部署|拒绝部署|能力冲突|(?:无法|不能|不支持)[^，。；]{0,20}(多人|联网|实时|账号|看板)"
)


def _flat(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _online_dependency_lines(text: str) -> list[str]:
    """返回实际引入外部依赖的分句，排除“不使用/禁止 CDN”等否定写法。"""
    found: list[str] = []
    negations = ("不使用", "不引", "无需", "禁止", "不得", "不要", "没有", "不依赖", "不加载", "不访问", "不调用")
    for raw in text.splitlines():
        for sentence in re.split(r"[。；;]", raw):
            sentence = sentence.strip()
            if not sentence:
                continue
            # 逗号/转折后继续检查，防止“不使用 CDN，但通过 CDN 引入”被整体跳过。
            for part in re.split(r"，|,|但是|但|然而", sentence):
                low = part.strip().lower()
                if not low:
                    continue
                has_url = bool(re.search(r"https?://", low))
                has_named_dependency = bool(
                    re.search(r"\bcdn\b|在线\s*api|外部(?:js|css)|外链(?:素材|脚本|模块)|在线字体", low)
                )
                if not (has_url or has_named_dependency):
                    continue
                if any(word in low for word in negations):
                    continue
                if has_url or any(
                    word in low
                    for word in ("使用", "引入", "通过", "调用", "加载", "如确需", "若需", "按需", "需要")
                ):
                    # 保留完整分句，便于识别“如确需 CDN，需联网加载”的联网声明。
                    found.append(sentence)
                    break
    return found


def detect_platform(text: str) -> str:
    if "通用大模型" in text or "<!doctype html>" in text.lower() or "单文件 html" in _flat(text).lower():
        return "general"
    if "飞象" in text:
        return "feixiang"
    if "星光" in text or "星火" in text:
        return "star"
    return "unknown"


def lint_text(text: str, platform: str = "auto") -> dict[str, Any]:
    errors: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []
    flat = _flat(text)
    low = flat.lower()
    platform = detect_platform(text) if platform == "auto" else platform

    def error(code: str, message: str) -> None:
        errors.append({"code": code, "message": message})

    def warning(code: str, message: str) -> None:
        warnings.append({"code": code, "message": message})

    if text.lstrip().lower().startswith(("<!doctype html", "<html")):
        warning(
            "W_HTML_ARTIFACT",
            "这是 HTML 成品；prompt_lint 只检查提示词或交付说明文本，HTML 成品不做静态质检。",
        )
        return {
            "platform": platform,
            "ok": True,
            "errors": [],
            "warnings": warnings,
            "stats": {
                "characters": len(text),
                "lines": len(text.splitlines()),
                "online_dependency_lines": [],
            },
        }

    if text.count("【") != text.count("】"):
        error("E_PLACEHOLDER_MISMATCH", "中文占位符【】数量不匹配，请检查可替换项。")

    online_lines = _online_dependency_lines(text)
    has_offline = bool(OFFLINE_RE.search(text))
    if has_offline and online_lines:
        default_offline = bool(re.search(r"默认.{0,30}(离线|无需联网)", text))
        conditional_declared_online = any(
            ("需联网" in line or "联网加载" in line)
            and any(word in line for word in ("如", "若", "需要时", "确需"))
            for line in online_lines
        )
        if not (default_offline and conditional_declared_online):
            error(
                "E_OFFLINE_CONFLICT",
                "同时承诺离线与引入 CDN/外链/在线服务；请删除外部依赖，或改为明确的联网版本。",
            )

    if platform == "general":
        has_single_html = bool(
            re.search(r"(?:单(?:个|一)?\s*文件|单一)\s*\.?\s*html", low)
            or "单个完整 html" in low
            or "单文件html" in low.replace(" ", "")
        )
        if not has_single_html:
            error("E_GENERAL_SINGLE_HTML", "通用大模型版缺少“完整单文件 HTML”交付约束。")
        if "完整" not in flat or "输出" not in flat:
            error("E_GENERAL_COMPLETE", "通用大模型版应明确要求完整输出、不截断。")
        if not re.search(r"离线|联网|外部依赖|cdn", low):
            warning("W_DEPENDENCY_UNCLEAR", "未说明离线或联网依赖，建议明确外部资源策略。")

    online_data = bool(
        re.search(r"多人|全班|实时.{0,8}看板|账号隔离|跨设备|联网提交|在线提交|共享数据|多人共享", flat)
    )
    if platform == "general" and online_data:
        has_backend = bool(BACKEND_RE.search(flat))
        has_platform_alternative = bool(PLATFORM_ALTERNATIVE_RE.search(flat))
        has_capability_limit = bool(CAPABILITY_LIMIT_RE.search(flat))
        # 仅改成本地单机不能满足原多人联网需求；必须自建后端，或明确限制并给平台替代。
        if not has_backend and not (has_platform_alternative and has_capability_limit):
            error(
                "E_DATA_BACKEND",
                "多人联网/实时看板需自建后端，或明确无后端限制并给飞象/星光替代；仅本地单机不足以满足原需求。",
            )

    data_sensitive = bool(
        re.search(r"数据回收|学生答题版|学生名单|班级学情|学生成绩|作业记录|学生作答", flat)
    )
    if data_sensitive and not PRIVACY_RE.search(flat):
        error("E_DATA_PRIVACY", "涉及学生数据，但缺少隐私、个人信息最小化或脱敏提醒。")

    if re.search(r"AI.{0,8}(分析|识别|总结|诊断|评定)|掌握程度.{0,8}(AI|自动)", flat, re.I):
        if not re.search(r"教师.{0,8}(确认|终审|复核|调整|修正)|人工复核", flat):
            warning("W_TEACHER_REVIEW", "AI 分析/学情判断建议保留教师确认、终审或修正机制。")

    if re.search(r"学生自主|课后自学|手机|移动端|自主学习", flat):
        if re.search(r"严禁.{0,6}滚动条|一屏无滚动|禁止.{0,6}滚动", flat):
            mixed_scope_ok = "混合" in flat and bool(
                re.search(r"(学生|自主|课后).{0,24}(允许|可以|自然).{0,6}滚动", flat)
            )
            if not mixed_scope_ok:
                error("E_SCENE_SCROLL", "学生自主/移动学习场景不应机械强制一屏无滚动。")

    if re.search(r"客观题|选择题|填空题|计算题|客观练习", flat):
        missing = []
        if "答案" not in flat:
            missing.append("答案")
        if not re.search(r"判定|判对错|判断对错|答对答错", flat):
            missing.append("判定")
        if not re.search(r"解析|错因", flat):
            missing.append("解析/错因")
        if missing:
            warning("W_OBJECTIVE_FEEDBACK", "客观练习缺少：" + "、".join(missing) + "。")

    if re.search(r"开放探究|开放任务|多解任务", flat):
        bad_unique = re.search(r"唯一答案", flat) and not re.search(
            r"不设.{0,6}唯一答案|不机械.{0,8}唯一答案|不要.{0,6}唯一答案", flat
        )
        missing_open = []
        if not re.search(r"试错|重试|探索|操作", flat):
            missing_open.append("试错/探索")
        if not re.search(r"证据|观察|记录", flat):
            missing_open.append("观察证据")
        if not re.search(r"引导|提示|反馈", flat):
            missing_open.append("引导/反馈")
        if bad_unique or missing_open:
            detail = "避免唯一答案拦截。" if bad_unique else ""
            if missing_open:
                detail += "建议补充：" + "、".join(missing_open) + "。"
            warning("W_OPEN_INQUIRY", "开放探究应强调试错、证据与引导。" + detail)

    professional = bool(re.search(r"公开课|赛课|专业模式|先教研", flat))
    if professional and not re.search(r"阶段\s*[1一]|教研.{0,8}(大纲|阶段)|分阶段提示词", flat):
        warning("W_PROFESSIONAL_MODE", "公开课/赛课/专业模式宜使用教研→大纲→交互→视觉→H5分阶段提示词。")

    if re.search(r"教学动画|互动课件|教学游戏", flat):
        if not re.search(r"评估证据|迁移|解释|学习单|练习|记录|测验|小测|问答", flat):
            warning("W_ASSESSMENT_EVIDENCE", "可考虑补充解释、迁移、记录或练习等理解证据，避免只看动画/通关。")

    # —— 偏好档（v4.0）默认关闭项与绘图选型核对 ——
    explicit_reason = re.search(
        r"显式要求|明确要求|用户要求|用户明确|确有价值|仅当|只有.{0,6}要求|按需保存|偏好档关闭",
        flat,
    )
    NEG = (
        r"(?:默认不|不默认|不使用|不用|不启用|不监听|不写入|不缓存|不转成|不转为|不转|不内嵌|"
        r"禁止|不要|无需|不|无)"
    )
    persist_negated = re.search(NEG + r"[^。；;，,]{0,12}localstorage", low)
    shortcut_negated = re.search(NEG + r"[^。；;，,]{0,12}(?:键盘|快捷键|翻页笔)", low)
    base64_negated = re.search(NEG + r"[^。；;，,]{0,12}base64", low)

    if re.search(r"localstorage", low) and not explicit_reason and not persist_negated:
        warning(
            "W_PERSIST_DEFAULT",
            "偏好档默认不用 localStorage（每次打开为干净初始态）；如确需保存，请写明是用户显式要求。",
        )

    if (
        re.search(r"快捷键|键盘|翻页笔|方向键|空格键|回车键", flat)
        and not explicit_reason
        and not shortcut_negated
    ):
        warning(
            "W_SHORTCUT_DEFAULT",
            "偏好档默认不加键盘快捷键/翻页笔（适配鼠标与白板触屏）；如确需，请写明是用户显式要求。",
        )

    if re.search(r"canvas", low) and not re.search(r"svg", low):
        warning(
            "W_DRAW_CANVAS",
            "二维几何与需独立操控的图形应使用 SVG；Canvas 仅用于像素级或大量粒子等例外，并写明理由。",
        )

    if re.search(r"加粗", flat) and not re.search(r"不加粗|不要加粗|不用加粗|禁用加粗|无加粗", flat):
        warning("W_BOLD", "偏好档要求全页文字不加粗；强调请用语义色、底色块或字号层级。")

    if re.search(r"渐变", flat) and not re.search(
        r"不用渐变|不要渐变|禁用渐变|无渐变|不使用渐变|不渐变", flat
    ):
        warning("W_GRADIENT", "偏好档禁用渐变填充；高亮填充与滑块圆点保持扁平纯色。")

    if re.search(r"base64", low) and not explicit_reason and not base64_negated:
        warning(
            "W_BASE64",
            "图片应保存到与 HTML 同目录并用相对路径调用；仅在用户明确要求时才内嵌 base64。",
        )

    if re.search(r"直出\s*html|手写单文件", low) and "学情分析" not in flat:
        warning("W_NO_ANALYSIS", "直出 HTML 模式应先给简短学情分析（认知难点＋互动设计意图）再出代码。")

    length = len(text)
    if (platform in {"feixiang", "star"} and length > 3500) or (platform == "general" and length > 6500):
        warning("W_PROMPT_OVERLOAD", "提示词较长，请删除无关约束；复杂应用或专业课件宜分阶段生成。")

    return {
        "platform": platform,
        "ok": not errors,
        "errors": errors,
        "warnings": warnings,
        "stats": {"characters": length, "lines": len(text.splitlines()), "online_dependency_lines": online_lines},
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", nargs="?", help="待检查提示词文本；省略时读取 stdin")
    parser.add_argument("--platform", choices=("auto", "general", "feixiang", "star", "unknown"), default="auto")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    parser.add_argument("--strict", action="store_true", help="警告也返回失败")
    args = parser.parse_args()

    if args.file:
        text = Path(args.file).read_text(encoding="utf-8")
    else:
        text = sys.stdin.read()
    if not text.strip():
        parser.error("没有可检查的文本")

    result = lint_text(text, args.platform)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"平台：{result['platform']}｜结果：{'通过' if result['ok'] else '未通过'}")
        for item in result["errors"]:
            print(f"ERROR {item['code']}：{item['message']}")
        for item in result["warnings"]:
            print(f"WARN  {item['code']}：{item['message']}")
        if not result["errors"] and not result["warnings"]:
            print("未发现静态结构问题；仍需人工核验教学、科学内容与平台实际效果。")

    return 1 if result["errors"] or (args.strict and result["warnings"]) else 0


if __name__ == "__main__":
    raise SystemExit(main())
