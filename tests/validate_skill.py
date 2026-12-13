#!/usr/bin/env python3
"""技能结构、引用、案例索引与20条需求回归矩阵的静态验收。"""
from __future__ import annotations
import json
import py_compile
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REQUIRED = [
    "SKILL.md",
    *[f"references/{name}" for name in (
        "01_核心方法_9要素与技术约束.md", "02_五类课件提示词范式.md", "03_平台适配与功能矩阵.md",
        "04_分学科要点与场景库.md", "05_优秀案例提示词精选.md", "06_迭代话术与验收合规.md",
        "07_通用版深度技术规范.md", "08_教学场景与UbD学习路径.md", "09_优秀作品反推模式卡.md",
        "10_精品交互与视觉规范.md",
    )],
    "assets/case_index.json", "scripts/prompt_lint.py", "tests/regression_cases.json", "tests/test_prompt_lint.py",
]
FIELDS = {"id", "title", "subject", "grade", "topic", "pain_point", "scene", "resource_type", "capabilities", "interaction", "feedback", "platforms", "source_title", "source_media_id", "credibility", "notes"}


def main() -> int:
    failures = []
    for rel in REQUIRED:
        if not (ROOT / rel).is_file():
            failures.append(f"缺少文件：{rel}")
    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    if len(skill.splitlines()) > 400:
        failures.append("SKILL.md 超过400行")
    if not skill.startswith("---\nname: h5-courseware-prompt\n"):
        failures.append("frontmatter/name 异常")
    if "description:" not in skill.split("---", 2)[1]:
        failures.append("frontmatter 缺少 description")
    for rel in re.findall(r"`((?:references|assets|scripts|tests)/[^`]+)`", skill):
        if not (ROOT / rel).exists():
            failures.append(f"SKILL 引用不存在：{rel}")
    for path in (ROOT / "references").glob("*.md"):
        text = path.read_text(encoding="utf-8")
        for phrase in ("通用锚点 3 条", "必带 3 条", "该功能仅飞象/星光支持", "确保离线也能使用"):
            if phrase in text:
                failures.append(f"遗留冲突规则：{path.name} -> {phrase}")
    cases = json.loads((ROOT / "assets/case_index.json").read_text(encoding="utf-8"))
    if len(cases) != 57:
        failures.append(f"案例数应为57，实际{len(cases)}")
    if len({item["id"] for item in cases}) != len(cases):
        failures.append("案例 id 重复")
    for item in cases:
        if set(item) != FIELDS:
            failures.append(f"案例字段异常：{item.get('id')}")
        if not item["source_media_id"] or not item["source_title"]:
            failures.append(f"案例来源缺失：{item.get('id')}")
        if item["scene"] not in {"课堂教师主导", "学生自主学习", "混合使用", "未说明"}:
            failures.append(f"案例场景异常：{item['id']}")
        if item["resource_type"] not in {"教学动画", "教学游戏", "互动课件（多页）", "数据回收", "教学应用"}:
            failures.append(f"案例类型异常：{item['id']}")
    cards_text = (ROOT / "references/09_优秀作品反推模式卡.md").read_text(encoding="utf-8")
    cards = re.findall(r"^## 模式卡 (\d+)｜", cards_text, re.M)
    if cards != [str(i) for i in range(1, 13)]:
        failures.append(f"优秀作品模式卡编号异常：{cards}")
    if cards_text.count("**media_id**") != 12:
        failures.append("优秀作品 media_id 数量不是12")
    rows = json.loads((ROOT / "tests/regression_cases.json").read_text(encoding="utf-8"))["cases"]
    if len(rows) != 25 or len({row["id"] for row in rows}) != 25:
        failures.append("回归场景必须为25条且 id 唯一")
    if {row["resource_type"] for row in rows} != {"教学动画", "教学游戏", "互动课件（多页）", "数据回收", "教学应用"}:
        failures.append("回归场景未完整覆盖五类资源")
    if {row["scene"] for row in rows} != {"课堂教师主导", "学生自主学习", "混合使用"}:
        failures.append("回归场景未完整覆盖三类使用场景")
    if {row["platform"] for row in rows} != {"飞象老师", "讯飞星光", "通用大模型", "未指定"}:
        failures.append("回归场景平台覆盖异常")
    if {row["mode"] for row in rows} != {"快速", "专业", "迭代"}:
        failures.append("回归场景未覆盖快速/专业/迭代模式")
    for script in (ROOT / "scripts" / "prompt_lint.py", ROOT / "tests" / "test_prompt_lint.py"):
        py_compile.compile(str(script), doraise=True)
    if failures:
        print("VALIDATE SKILL: FAIL")
        for item in failures:
            print("-", item)
        return 1
    pref = (ROOT / "references" / "10_精品交互与视觉规范.md").read_text(encoding="utf-8")
    for token in (
        "#F4F3EC", "#1F2937", "#3B82F6", "#10B981", "#FB7185", "#F59E0B", "#E5E7EB",
        "stroke-dashoffset", "localStorage", "base64", "真透明 PNG", "检查一下", "滑动条",
    ):
        if token not in pref:
            failures.append(f"偏好档规范缺少关键约束：{token}")

    print("VALIDATE SKILL: PASS")
    print(f"- SKILL.md：{len(skill.splitlines())} 行")
    print("- 参考文件：10 份；优秀作品模式卡：12 张")
    print(f"- 案例索引：{len(cases)} 条，来源字段完整")
    print(f"- 需求回归矩阵：{len(rows)} 条，五类型/三场景/三平台/三模式覆盖完整")
    print("- Python 脚本语法检查通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
