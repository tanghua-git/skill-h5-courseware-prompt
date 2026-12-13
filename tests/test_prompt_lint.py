#!/usr/bin/env python3
import importlib.util
import unittest
from pathlib import Path

SCRIPT = Path(__file__).parents[1] / "scripts" / "prompt_lint.py"
SPEC = importlib.util.spec_from_file_location("prompt_lint", SCRIPT)
lint_module = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(lint_module)


class PromptLintTests(unittest.TestCase):
    def lint(self, text, platform="auto"):
        return lint_module.lint_text(text, platform)

    def codes(self, result, level="errors"):
        return {item["code"] for item in result[level]}

    def general_good(self, extra=""):
        return (
            "【提示词 · 通用大模型版】输出完整单文件 HTML，完整输出不截断，"
            "CSS/JS 内联，不使用 CDN，完全离线可运行。学生拖动参数并观察反馈。" + extra
        )

    def test_01_good_general_offline(self):
        result = self.lint(self.general_good())
        self.assertTrue(result["ok"], result)

    def test_02_offline_cdn_conflict(self):
        self.assertIn("E_OFFLINE_CONFLICT", self.codes(self.lint(self.general_good(" 通过 CDN 引入 Three.js。"))))

    def test_03_offline_url_conflict(self):
        self.assertIn("E_OFFLINE_CONFLICT", self.codes(self.lint(self.general_good(" 加载 https://example.com/a.js。"))))

    def test_04_negated_cdn_is_not_dependency(self):
        self.assertNotIn("E_OFFLINE_CONFLICT", self.codes(self.lint(self.general_good(" 禁止引入任何外部 CSS。"))))

    def test_05_default_offline_optional_online(self):
        text = "【通用大模型版】输出完整单文件 HTML，完整输出不截断。默认不使用外部依赖，离线双击可运行；如确需 CDN，需联网加载并显示失败提示。"
        self.assertNotIn("E_OFFLINE_CONFLICT", self.codes(self.lint(text)))

    def test_06_general_single_html_required(self):
        self.assertIn("E_GENERAL_SINGLE_HTML", self.codes(self.lint("通用大模型：输出完整代码，无需联网。")))

    def test_07_general_complete_required(self):
        self.assertIn("E_GENERAL_COMPLETE", self.codes(self.lint("通用大模型：输出单文件 HTML，无需联网。")))

    def test_08_general_dependency_warning(self):
        self.assertIn("W_DEPENDENCY_UNCLEAR", self.codes(self.lint("通用大模型：输出完整单文件 HTML，完整输出不截断。"), "warnings"))

    def test_09_data_backend_required(self):
        self.assertIn("E_DATA_BACKEND", self.codes(self.lint(self.general_good(" 全班联网提交，教师实时看板；注意隐私。"))))

    def test_10_data_backend_explicit(self):
        result = self.lint(self.general_good(" 全班联网提交，教师实时看板；需要自建后端和服务器部署；注意隐私。"))
        self.assertNotIn("E_DATA_BACKEND", self.codes(result))

    def test_11_local_multiuser_not_allowed(self):
        self.assertIn("E_DATA_BACKEND", self.codes(self.lint(self.general_good(" 用 localStorage 实现多人共享数据。"))))

    def test_12_local_tool_ok(self):
        self.assertNotIn("E_DATA_BACKEND", self.codes(self.lint(self.general_good(" 用 localStorage 保存本地进度。"))))

    def test_13_privacy_required(self):
        self.assertIn("E_DATA_PRIVACY", self.codes(self.lint("【飞象老师版】生成数据回收和学生答题版。", "feixiang")))

    def test_14_privacy_present(self):
        result = self.lint("【飞象老师版】生成数据回收和学生答题版，注意个人信息最小化。", "feixiang")
        self.assertNotIn("E_DATA_PRIVACY", self.codes(result))

    def test_15_ai_teacher_review_warning(self):
        result = self.lint("【飞象老师版】使用 AI 分析学生作业并给出掌握建议，注意隐私。", "feixiang")
        self.assertIn("W_TEACHER_REVIEW", self.codes(result, "warnings"))

    def test_16_ai_teacher_review_present(self):
        result = self.lint("【飞象老师版】AI 分析后由教师终审确认，注意隐私。", "feixiang")
        self.assertNotIn("W_TEACHER_REVIEW", self.codes(result, "warnings"))

    def test_17_placeholder_mismatch(self):
        self.assertIn("E_PLACEHOLDER_MISMATCH", self.codes(self.lint(self.general_good(" 【学段"))))

    def test_18_autonomous_scroll_conflict(self):
        self.assertIn("E_SCENE_SCROLL", self.codes(self.lint(self.general_good(" 学生手机自主学习，严禁出现任何滚动条。"))))

    def test_19_classroom_single_screen_allowed(self):
        result = self.lint(self.general_good(" 课堂教师大屏演示，严禁出现任何滚动条。"))
        self.assertNotIn("E_SCENE_SCROLL", self.codes(result))

    def test_20_objective_feedback_warning(self):
        self.assertIn("W_OBJECTIVE_FEEDBACK", self.codes(self.lint("【飞象老师版】生成10道选择题闯关。", "feixiang"), "warnings"))

    def test_21_objective_feedback_present(self):
        result = self.lint("【飞象老师版】生成选择题，即时判定，给答案与解析。", "feixiang")
        self.assertNotIn("W_OBJECTIVE_FEEDBACK", self.codes(result, "warnings"))

    def test_22_open_inquiry_warning(self):
        self.assertIn("W_OPEN_INQUIRY", self.codes(self.lint("【飞象老师版】开放探究必须按唯一答案拦截。", "feixiang"), "warnings"))

    def test_23_open_inquiry_allowed(self):
        result = self.lint("【飞象老师版】开放探究不设唯一答案拦截，允许试错，给观察证据与引导。", "feixiang")
        self.assertNotIn("W_OPEN_INQUIRY", self.codes(result, "warnings"))

    def test_24_professional_mode_warning(self):
        self.assertIn("W_PROFESSIONAL_MODE", self.codes(self.lint("【飞象老师版】用于公开课，直接生成全部内容。", "feixiang"), "warnings"))

    def test_25_professional_staged_ok(self):
        result = self.lint("【飞象老师版】公开课，阶段1教研，阶段2大纲，分阶段提示词。", "feixiang")
        self.assertNotIn("W_PROFESSIONAL_MODE", self.codes(result, "warnings"))

    def test_26_prompt_overload_warning(self):
        self.assertIn("W_PROMPT_OVERLOAD", self.codes(self.lint("【飞象老师版】" + "具体交互。" * 900, "feixiang"), "warnings"))

    def test_27_assessment_evidence_warning(self):
        self.assertIn("W_ASSESSMENT_EVIDENCE", self.codes(self.lint("【飞象老师版】做一个教学动画，播放后结束。", "feixiang"), "warnings"))

    def test_28_assessment_evidence_present(self):
        result = self.lint("【飞象老师版】做一个教学动画，最后完成迁移题。", "feixiang")
        self.assertNotIn("W_ASSESSMENT_EVIDENCE", self.codes(result, "warnings"))

    def test_29_same_sentence_negation_does_not_hide_cdn(self):
        text = "【通用大模型版】输出完整单文件 HTML，完整输出不截断。不使用外部依赖，通过 CDN 引入 Three.js，完全离线可运行。"
        self.assertIn("E_OFFLINE_CONFLICT", self.codes(self.lint(text)))

    def test_30_unrelated_cannot_is_not_backend_proof(self):
        result = self.lint(self.general_good(" 不能调整配色，全班联网提交教师实时看板；注意隐私。"))
        self.assertIn("E_DATA_BACKEND", self.codes(result))

    def test_31_objective_requires_judgement(self):
        result = self.lint("【飞象老师版】选择题给答案与解析。", "feixiang")
        self.assertIn("W_OBJECTIVE_FEEDBACK", self.codes(result, "warnings"))

    def test_32_open_inquiry_requires_guidance(self):
        result = self.lint("【飞象老师版】开放探究允许试错并记录观察证据。", "feixiang")
        self.assertIn("W_OPEN_INQUIRY", self.codes(result, "warnings"))

    def test_33_mixed_scene_scroll_scope(self):
        result = self.lint(self.general_good(" 混合使用：课堂演示页严禁滚动条，学生自主视图允许自然滚动。"))
        self.assertNotIn("E_SCENE_SCROLL", self.codes(result))

    def test_34_local_only_is_not_enough_for_online_request(self):
        result = self.lint(self.general_good(" 全班联网提交、教师实时看板；改为本地单机，注意隐私。"))
        self.assertIn("E_DATA_BACKEND", self.codes(result))

    def test_35_platform_alternative_with_limit_ok(self):
        result = self.lint(self.general_good(" 不能无后端实现全班联网提交，推荐飞象老师替代，注意隐私。"))
        self.assertNotIn("E_DATA_BACKEND", self.codes(result))

    def test_36_platform_name_alone_is_not_alternative(self):
        result = self.lint(self.general_good(" 全班联网提交、教师实时看板；也可使用飞象老师，注意隐私。"))
        self.assertIn("E_DATA_BACKEND", self.codes(result))

    def test_37_rejected_deployment_is_not_backend_solution(self):
        result = self.lint(self.general_good(" 全班联网提交、教师实时看板；不要部署服务器，改为本地单机，注意隐私。"))
        self.assertIn("E_DATA_BACKEND", self.codes(result))

    def test_38_rejected_deployment_with_platform_alternative_ok(self):
        result = self.lint(self.general_good(" 全班联网提交、教师实时看板；不要部署服务器，推荐飞象老师替代，注意隐私。"))
        self.assertNotIn("E_DATA_BACKEND", self.codes(result))


    def test_39_persist_default_warning(self):
        result = self.lint(self.general_good(" 用 localStorage 保存进度。"))
        self.assertIn("W_PERSIST_DEFAULT", self.codes(result, "warnings"))

    def test_40_persist_explicit_ok(self):
        result = self.lint(self.general_good(" 用户明确要求保存进度，用 localStorage。"))
        self.assertNotIn("W_PERSIST_DEFAULT", self.codes(result, "warnings"))

    def test_41_shortcut_default_warning(self):
        result = self.lint(self.general_good(" 监听键盘方向键翻页。"))
        self.assertIn("W_SHORTCUT_DEFAULT", self.codes(result, "warnings"))

    def test_42_shortcut_explicit_ok(self):
        result = self.lint(self.general_good(" 用户要求支持翻页笔，监听方向键。"))
        self.assertNotIn("W_SHORTCUT_DEFAULT", self.codes(result, "warnings"))

    def test_43_canvas_without_svg_warning(self):
        result = self.lint(self.general_good(" 用 Canvas 绘制二维几何图形。"))
        self.assertIn("W_DRAW_CANVAS", self.codes(result, "warnings"))

    def test_44_canvas_with_svg_ok(self):
        result = self.lint(self.general_good(" 二维几何用 SVG 绘制；Canvas 仅用于像素级处理并说明理由。"))
        self.assertNotIn("W_DRAW_CANVAS", self.codes(result, "warnings"))

    def test_45_bold_and_gradient_warning(self):
        result = self.lint(self.general_good(" 标题加粗，按钮用渐变填充。"))
        codes = self.codes(result, "warnings")
        self.assertIn("W_BOLD", codes)
        self.assertIn("W_GRADIENT", codes)

    def test_46_bold_gradient_negated_ok(self):
        result = self.lint(self.general_good(" 文字不加粗，禁用渐变填充。"))
        codes = self.codes(result, "warnings")
        self.assertNotIn("W_BOLD", codes)
        self.assertNotIn("W_GRADIENT", codes)

    def test_47_base64_warning_and_explicit_ok(self):
        self.assertIn("W_BASE64", self.codes(self.lint(self.general_good(" 图片转 base64 内嵌。")), "warnings"))
        result = self.lint(self.general_good(" 用户明确要求图片内嵌 base64。"))
        self.assertNotIn("W_BASE64", self.codes(result, "warnings"))

    def test_48_direct_html_requires_analysis(self):
        result = self.lint("【直出 HTML 模式】输出完整单文件 HTML，完整输出不截断，CSS/JS 内联。")
        self.assertIn("W_NO_ANALYSIS", self.codes(result, "warnings"))
        result2 = self.lint("【直出 HTML 模式】先给学情分析（认知难点＋互动设计意图），再输出完整单文件 HTML，完整输出不截断。")
        self.assertNotIn("W_NO_ANALYSIS", self.codes(result2, "warnings"))


    def test_49_negated_defaults_no_warning(self):
        result = self.lint(self.general_good(" 默认不使用 localStorage，默认不加键盘快捷键，图片不转成 base64。"))
        codes = self.codes(result, "warnings")
        self.assertNotIn("W_PERSIST_DEFAULT", codes)
        self.assertNotIn("W_SHORTCUT_DEFAULT", codes)
        self.assertNotIn("W_BASE64", codes)

    def test_50_html_artifact_is_skipped(self):
        html = "<!DOCTYPE html><html><head><title>三角形内角和</title></head><body><svg></svg></body></html>"
        result = self.lint(html)
        self.assertTrue(result["ok"], result)
        self.assertEqual(self.codes(result), set())
        self.assertIn("W_HTML_ARTIFACT", self.codes(result, "warnings"))


    def test_51_prompt_with_doctype_phrase_still_checked(self):
        text = (
            "【提示词 · 通用大模型版】输出完整单文件 HTML，完整输出不截断，从 <!DOCTYPE html> 到 </html>。"
            "通过 CDN 引入 ECharts，完全离线可运行。"
        )
        result = self.lint(text)
        self.assertIn("E_OFFLINE_CONFLICT", self.codes(result))
        self.assertNotIn("W_HTML_ARTIFACT", self.codes(result, "warnings"))

    def test_52_negation_variants_no_warning(self):
        result = self.lint(
            self.general_good(" 页面不写入 localStorage 缓存，本课件不监听键盘事件，图片不默认转 base64 内嵌。")
        )
        codes = self.codes(result, "warnings")
        self.assertNotIn("W_PERSIST_DEFAULT", codes)
        self.assertNotIn("W_SHORTCUT_DEFAULT", codes)
        self.assertNotIn("W_BASE64", codes)

    def test_53_real_usage_still_warns(self):
        result = self.lint(self.general_good(" 用 localStorage 缓存进度，监听键盘方向键，图片转 base64 内嵌。"))
        codes = self.codes(result, "warnings")
        self.assertIn("W_PERSIST_DEFAULT", codes)
        self.assertIn("W_SHORTCUT_DEFAULT", codes)
        self.assertIn("W_BASE64", codes)


if __name__ == "__main__":
    unittest.main()
