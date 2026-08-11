import re
from pathlib import Path

from .models import CaseResult, EvalRun, SourceSnapshot


CHECKS = (
    ("报告已生成", "report_present", "20"),
    ("来源数量符合用例范围", "source_count_in_range", "15"),
    ("报告包含引用", "has_citations", "10"),
    ("引用编号全部有效", "citations_valid", "20"),
    ("来源利用率", "source_utilization", "15 × 利用率"),
    ("来源均包含有效正文证据", "evidence_integrity", "15"),
    ("反思轮次未超过上限", "iteration_within_limit", "5"),
)


def _yes_no(value: bool) -> str:
    return "是" if value else "否"


def _pass_fail(value: bool) -> str:
    return "通过" if value else "未通过"


def _failed_checks(result: CaseResult) -> list[str]:
    score = result.deterministic
    return [
        label
        for label, field, _ in CHECKS
        if field != "source_utilization" and not getattr(score, field)
    ]


def _demote_headings(markdown: str, levels: int = 2) -> str:
    """让被测报告的标题保留层级，但不破坏审阅稿的主结构。"""

    def replace(match: re.Match[str]) -> str:
        hashes = match.group(1)
        return "#" * min(6, len(hashes) + levels) + match.group(2)

    return re.sub(r"^(#{1,6})(\s+)", replace, markdown, flags=re.MULTILINE)


def _quote_evidence(content: str) -> str:
    if not content.strip():
        return "> （无正文证据）"
    return "\n".join(f"> {line}" if line else ">" for line in content.splitlines())


def _source_title(source: SourceSnapshot) -> str:
    title = source.title.strip() or "未命名来源"
    return title.replace("|", "\\|").replace("\n", " ")


def _table_text(value: str) -> str:
    return value.strip().replace("|", "\\|").replace("\n", "<br>")


def _verdict_text(verdict: str) -> str:
    return {
        "supported": "充分支持",
        "partial": "部分支持",
        "unsupported": "引用不支持",
        "unverifiable": "无法验证",
    }.get(verdict, verdict)


def _percent(value: float | None) -> str:
    return "未记录" if value is None else f"{value:.1%}"


def build_case_report(
    result: CaseResult,
    overview_filename: str | None = None,
) -> str:
    score = result.deterministic
    expected_sources = (
        f"{result.min_sources}～{result.max_sources}"
        if result.min_sources is not None and result.max_sources is not None
        else "旧结果未记录"
    )
    lines = [f"# 用例审阅：{result.case_id}", ""]
    if overview_filename:
        lines.extend([f"[← 返回评测总览](../{overview_filename})", ""])

    lines.extend(
        [
            "## 一、输入与评测要求",
            "",
            f"- 用户问题：{result.query}",
            f"- 用例集合：`{'核心评测' if result.suite == 'core' else 'Smoke'}`",
            f"- 用例分类：`{result.category}`",
            f"- 标签：{', '.join(f'`{tag}`' for tag in result.tags) if result.tags else '无'}",
            f"- 期望有效来源数：{expected_sources}",
            "- 必须覆盖的来源域名："
            + ("、".join(result.required_domains) if result.required_domains else "无"),
            "- 评分要点：",
        ]
    )
    if result.rubric:
        lines.extend(f"  - {item}" for item in result.rubric)
    else:
        lines.append("  - 旧结果未记录评分要点")

    lines.extend(
        [
            "",
            "## 二、执行结果",
            "",
            "| 指标 | 结果 |",
            "|---|---:|",
            f"| 执行状态 | {'失败' if result.error else '完成'} |",
            f"| 结构门禁 | {_pass_fail(score.passed)} |",
            f"| 审计后质量总分 | {f'{result.audited_quality_score:.2f}/100' if result.judge else '未评'} |",
            f"| 耗时 | {result.duration_seconds:.2f} 秒 |",
            f"| 有效来源数 | {len(result.sources)} |",
            f"| 反思轮次 | {result.iteration} |",
            f"| 系统判断信息充分 | {_yes_no(result.is_sufficient)} |",
            f"| 模型调用次数 | {result.usage.llm_calls} |",
            f"| 搜索查询数 | {result.usage.search_queries} |",
            f"| 输入/输出Token | {result.usage.input_tokens}/{result.usage.output_tokens} |",
            f"| 估算成本 | {f'${result.usage.estimated_cost_usd:.6f}' if result.usage.estimated_cost_usd is not None else '未配置价格'} |",
        ]
    )
    if result.error:
        lines.extend(["", f"> 执行错误：{result.error}"])

    lines.extend(
        [
            "",
            "## 三、研究过程状态",
            "",
            "> 查询按实际执行轮次记录，可用于检查补充搜索是否真正覆盖了缺失角度。",
            "",
            "| 搜索查询 | 用途 |",
            "|---|---|",
        ]
    )
    for item in result.search_queries:
        query = item.query.replace("|", "\\|").replace("\n", " ")
        purpose = item.purpose.replace("|", "\\|").replace("\n", " ")
        lines.append(f"| {query} | {purpose or '-'} |")
    if not result.search_queries:
        lines.append("| - | 旧结果未记录或未生成查询 |")
    lines.extend(["", "### 反思历史", ""])
    if result.reflections:
        lines.extend(["| 轮次 | 判断 | 缺失角度 |", "|---:|---:|---|"])
        for reflection in result.reflections:
            missing = "、".join(reflection.missing_aspects) or "无"
            lines.append(
                f"| {reflection.round} | "
                f"{'信息充分' if reflection.is_sufficient else '信息不足'} | {missing} |"
            )
    else:
        lines.append("旧结果未记录完整反思历史。")
    lines.extend(["", "### 专家与工具轨迹", ""])
    if result.agent_trace:
        lines.extend(
            [
                "| 专家 | 回合 | 查询 | 来源 | 工具调用 | 错误 |",
                "|---|---:|---:|---:|---|---|",
            ]
        )
        for trace in result.agent_trace:
            tools = " → ".join(trace.get("tool_calls", [])) or "-"
            error = _table_text(trace.get("error", "")) or "-"
            lines.append(
                f"| {trace.get('agent_name', '-')} | {trace.get('turns', '-')} | "
                f"{len(trace.get('search_queries', []))} | {trace.get('sources', 0)} | "
                f"{tools} | {error} |"
            )
    else:
        lines.append("该版本未记录多Agent工具轨迹。")
    lines.extend(
        [
            "",
            f"- 最终反思判断：{'信息充分' if result.is_sufficient else '信息不足'}",
            "- 最终缺失角度："
            + ("、".join(result.missing_aspects) if result.missing_aspects else "无"),
            "",
            "## 四、结构门禁与客观检查",
            "",
            "> 以下项目只判断产物是否可用，不计入研究质量总分。",
            "",
            "| 检查项 | 结果 | 说明 |",
            "|---|---:|---|",
        ]
    )
    for label, field, _weight in CHECKS:
        value = getattr(score, field)
        if field == "source_utilization":
            result_text = f"{value:.1%}"
            detail = "已引用来源：" + (
                "、".join(score.cited_source_ids) if score.cited_source_ids else "无"
            )
        else:
            result_text = _pass_fail(value)
            detail = ""
            if field == "citations_valid" and score.invalid_citation_ids:
                detail = "无效引用：" + "、".join(score.invalid_citation_ids)
        lines.append(f"| {label} | {result_text} | {detail} |")

    lines.extend(
        [
            "",
            "### 指定来源域名覆盖",
            "",
            f"- 覆盖率：{score.required_domain_coverage:.1%}",
            "- 缺失域名："
            + ("、".join(score.missing_required_domains) if score.missing_required_domains else "无"),
        ]
    )

    lines.extend(["", "## 五、语义裁判", ""])
    if result.judge:
        lines.extend(
            [
                f"**审计后质量总分：{result.audited_quality_score:.2f}/100**",
                "",
                f"- 裁判原始加权分：{result.judge.quality_score:.2f}/100",
                f"- 可审计指标分：{result.auditable_component_score if result.auditable_component_score is not None else '数据不足'}/100",
                "",
                "| 维度 | 权重 | 原始分 | 加权得分 |",
                "|---|---:|---:|---:|",
                f"| 正确性 | 25% | {result.judge.correctness}/5 | {result.judge.correctness * 5:.1f}/25 |",
                f"| 任务覆盖 | 20% | {result.judge.completeness}/5 | {result.judge.completeness * 4:.1f}/20 |",
                f"| 证据支撑 | 25% | {result.judge.evidence_grounding}/5 | {result.judge.evidence_grounding * 5:.1f}/25 |",
                f"| 来源质量 | 10% | {result.judge.source_quality}/5 | {result.judge.source_quality * 2:.1f}/10 |",
                f"| 时间严谨性 | 10% | {result.judge.temporal_rigor}/5 | {result.judge.temporal_rigor * 2:.1f}/10 |",
                f"| 分析深度 | 10% | {result.judge.analysis_depth}/5 | {result.judge.analysis_depth * 2:.1f}/10 |",
                "",
                "### 硬性封顶审计",
                "",
                *(
                    [f"- {item}" for item in result.quality_adjustments]
                    if result.quality_adjustments
                    else ["- 未触发封顶规则"]
                ),
                "",
                f"> 裁判说明：{result.judge.reason.strip()}",
                "",
                "### 可审计质量指标",
                "",
                "| 指标 | 结果 |",
                "|---|---:|",
                f"| Rubric覆盖率（单项≥4分） | {_percent(result.judge.rubric_coverage_rate)} |",
                f"| 关键主张支持率（部分支持计0.5） | {_percent(result.judge.claim_support_rate)} |",
                f"| 可信来源比例 | {_percent(result.judge.trusted_source_rate)} |",
                f"| 不支持主张数 | {sum(item.verdict == 'unsupported' for item in result.judge.claim_assessments)} |",
                f"| 无法验证主张数 | {sum(item.verdict == 'unverifiable' for item in result.judge.claim_assessments)} |",
                f"| 时间问题数 | {len(result.judge.temporal_issues)} |",
            ]
        )
        lines.extend(["", "### Rubric逐项评分", ""])
        if result.judge.rubric_assessments:
            lines.extend(["| 评分要求 | 得分 | 理由 |", "|---|---:|---|"])
            for item in result.judge.rubric_assessments:
                lines.append(
                    f"| {_table_text(item.criterion)} | {item.score}/5 | "
                    f"{_table_text(item.reason)} |"
                )
        else:
            lines.append("旧裁判结果未记录逐项评分。")

        lines.extend(["", "### 关键事实主张核验", ""])
        if result.judge.claim_assessments:
            lines.extend(
                [
                    "| 主要主张 | 引用 | 判定 | 理由 |",
                    "|---|---|---:|---|",
                ]
            )
            for item in result.judge.claim_assessments:
                citations = "、".join(item.citation_ids) if item.citation_ids else "无"
                lines.append(
                    f"| {_table_text(item.claim)} | {citations} | "
                    f"{_verdict_text(item.verdict)} | {_table_text(item.reason)} |"
                )
        else:
            lines.append("旧裁判结果未记录主张级核验。")

        lines.extend(["", "### 关键问题", ""])
        if result.judge.critical_issues:
            lines.extend(f"- {issue}" for issue in result.judge.critical_issues)
        else:
            lines.append("未发现足以显著影响报告质量的关键问题。")

        lines.extend(["", "### 来源质量核验", ""])
        if result.judge.source_assessments:
            lines.extend(["| 来源 | 等级 | 理由 |", "|---|---:|---|"])
            tier_names = {
                "primary": "一手来源",
                "authoritative": "权威来源",
                "secondary": "二手来源",
                "low_quality": "低质量/难判断",
            }
            for item in result.judge.source_assessments:
                lines.append(
                    f"| {item.source_id} | {tier_names[item.tier]} | "
                    f"{_table_text(item.reason)} |"
                )
        else:
            lines.append("旧裁判结果未记录来源分级。")

        lines.extend(["", "### 时间问题", ""])
        if result.judge.temporal_issues:
            lines.extend(f"- {issue}" for issue in result.judge.temporal_issues)
        else:
            lines.append("未发现时间错误。")
    elif result.judge_error:
        lines.extend(
            [
                "语义裁判调用失败，但不影响本题研究报告和硬指标结果。",
                "",
                f"> 裁判错误：{result.judge_error}",
            ]
        )
    else:
        lines.append("本次运行未启用 LLM 语义裁判。")

    lines.extend(["", "## 六、完整生成报告", ""])
    if result.report.strip():
        lines.append(_demote_headings(result.report.strip()))
    else:
        lines.append("（未生成报告）")

    lines.extend(
        [
            "",
            "## 七、来源与引用情况",
            "",
            "| 来源 | 报告已引用 | 正文证据有效 | 标题与链接 |",
            "|---|---:|---:|---|",
        ]
    )
    cited_ids = set(score.cited_source_ids)
    for source in result.sources:
        lines.append(
            f"| {source.source_id} | {_yes_no(source.source_id in cited_ids)} | "
            f"{_yes_no(source.has_evidence)} | [{_source_title(source)}]({source.url}) |"
        )
    if not result.sources:
        lines.append("| - | - | - | 未获取到来源 |")

    lines.extend(["", "## 八、正文证据快照", ""])
    for source in result.sources:
        lines.extend(
            [
                f"### {source.source_id} · {_source_title(source)}",
                "",
                f"- URL：{source.url}",
                f"- 报告是否引用：{_yes_no(source.source_id in cited_ids)}",
                f"- 提取器判断有效：{_yes_no(source.has_evidence)}",
                "",
                _quote_evidence(source.content),
                "",
            ]
        )
    if not result.sources:
        lines.append("（无来源证据）\n")

    lines.extend(
        [
            "---",
            "",
            "人工复核建议：先检查完整报告中的关键结论，再根据引用编号核对本页正文证据；硬指标通过不等于事实正确。",
        ]
    )
    return "\n".join(lines) + "\n"


def build_run_report(run: EvalRun, case_report_dir: str | None = None) -> str:
    metadata = run.metadata
    summary = run.summary
    lines = [
        "# DeepResearch 评测总览",
        "",
        "> 本页用于定位整体回归和异常用例。每道题的完整回答、评分明细及正文证据请点击用例名称查看。",
        "",
        "## 运行信息",
        "",
        f"- 实验名称：`{metadata.label}`",
        f"- Git提交：`{metadata.git_commit}`",
        f"- 工作区状态：{'存在未提交改动' if metadata.git_dirty else '干净'}",
        f"- 工作区指纹：`{metadata.workspace_sha256 or '-'}`",
        f"- 被测模型：`{metadata.model_name}`",
        f"- 语义裁判：{metadata.judge_model or '未启用'}",
        f"- 评测时间：{metadata.created_at}",
        f"- 用例文件SHA256：`{metadata.cases_sha256}`",
        "",
        "## 总体结果",
        "",
        "| 指标 | 结果 |",
        "|---|---:|",
        f"| 用例总数 | {summary.total_cases} |",
        f"| 成功完成 | {summary.completed_cases} |",
        f"| 执行失败 | {summary.failed_cases} |",
        f"| 等待执行 | {summary.pending_cases} |",
        f"| 核心用例/Smoke | {summary.core_cases}/{summary.smoke_cases} |",
        f"| 结构门禁通过 | {sum(result.deterministic.passed for result in run.results)}/{len(run.results)} |",
        f"| 核心用例平均质量分 | {summary.core_average_quality_score if summary.core_average_quality_score is not None else '未评'} |",
        f"| 全部用例平均质量分 | {summary.average_judge_score if summary.average_judge_score is not None else '未评'} |",
        f"| 平均耗时（秒） | {summary.average_duration_seconds:.2f} |",
        f"| 平均有效来源数 | {summary.average_sources:.2f} |",
        f"| 平均反思轮次 | {summary.average_iterations:.2f} |",
        f"| 模型调用总数 | {summary.total_llm_calls} |",
        f"| 搜索查询总数 | {summary.total_search_queries} |",
        f"| 输入/输出Token | {summary.total_input_tokens}/{summary.total_output_tokens} |",
        f"| 估算总成本 | {f'${summary.total_estimated_cost_usd:.6f}' if summary.total_estimated_cost_usd is not None else '未配置价格'} |",
        "",
        "## 分用例结果",
        "",
        "| 用例 | 集合 | 分类 | 结构门禁 | 质量分 | Rubric覆盖 | 主张支持 | 耗时 | Token | 异常 |",
        "|---|---:|---|---:|---:|---:|---:|---:|---:|---|",
    ]

    for result in run.results:
        judge_score = result.audited_quality_score if result.judge else "未评"
        rubric_coverage = _percent(result.judge.rubric_coverage_rate) if result.judge else "未评"
        claim_support = _percent(result.judge.claim_support_rate) if result.judge else "未评"
        case_label = result.case_id
        if case_report_dir:
            case_label = f"[{case_label}]({case_report_dir}/{result.case_id}.md)"
        failed = _failed_checks(result)
        abnormal = "执行失败" if result.error else "、".join(failed) if failed else "-"
        query = result.query.replace("|", "\\|").replace("\n", " ")
        lines.append(
            f"| {case_label} | {'核心' if result.suite == 'core' else 'Smoke'} | "
            f"{result.category} | {_pass_fail(result.deterministic.passed)} | "
            f"{judge_score} | {rubric_coverage} | {claim_support} | "
            f"{result.duration_seconds:.2f}s | {result.usage.total_tokens} | {abnormal} |"
        )

    lines.extend(
        [
            "",
            "## 人工审阅方式",
            "",
            "1. 先在上表定位质量分较低、结构门禁失败或执行失败的用例。",
            "2. 点击用例名称进入独立审阅稿，直接阅读该题的完整生成报告。",
            "3. 按报告中的 `[S1]` 等引用，核对同一页面底部保存的正文证据快照。",
            "4. 结合用例评分要点判断是否遗漏、误引或把未来信息写成既成事实。",
            "",
            "## 结果边界",
            "",
            "- 硬指标只检查报告结构和证据链完整性，不代表事实准确率。",
            "- LLM裁判可能存在模型偏差，重要结论仍需人工抽查。",
            "- 在线搜索结果会随时间变化，版本对比应尽量在接近的时间段运行。",
        ]
    )
    return "\n".join(lines) + "\n"


def write_report_bundle(run: EvalRun, overview_path: Path) -> Path:
    """写入一个总览和一组逐用例审阅稿，返回用例目录。"""
    overview_path.parent.mkdir(parents=True, exist_ok=True)
    case_dir = overview_path.parent / f"{overview_path.stem}-cases"
    case_dir.mkdir(parents=True, exist_ok=True)
    for result in run.results:
        case_path = case_dir / f"{result.case_id}.md"
        case_path.write_text(
            build_case_report(result, overview_path.name),
            encoding="utf-8",
        )
    overview_path.write_text(
        build_run_report(run, case_dir.name),
        encoding="utf-8",
    )
    return case_dir
