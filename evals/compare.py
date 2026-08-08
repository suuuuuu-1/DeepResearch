import argparse
from pathlib import Path

from .models import EvalRun


def load_run(path: Path) -> EvalRun:
    return EvalRun.model_validate_json(path.read_text(encoding="utf-8"))


def _delta(candidate: float | None, baseline: float | None) -> str:
    if candidate is None or baseline is None:
        return "-"
    return f"{candidate - baseline:+.2f}"


def _display(value: float | None) -> str:
    return "-" if value is None else f"{value:.2f}"


def build_report(baseline: EvalRun, candidate: EvalRun) -> str:
    baseline_results = {result.case_id: result for result in baseline.results}
    candidate_results = {result.case_id: result for result in candidate.results}
    shared_ids = sorted(baseline_results.keys() & candidate_results.keys())
    baseline_core_scores = [
        result.audited_quality_score
        for result in baseline.results
        if result.suite == "core" and result.audited_quality_score is not None
    ]
    candidate_core_scores = [
        result.audited_quality_score
        for result in candidate.results
        if result.suite == "core" and result.audited_quality_score is not None
    ]
    baseline_core_quality = (
        round(sum(baseline_core_scores) / len(baseline_core_scores), 3)
        if baseline_core_scores else None
    )
    candidate_core_quality = (
        round(sum(candidate_core_scores) / len(candidate_core_scores), 3)
        if candidate_core_scores else None
    )

    lines = [
        "# DeepResearch 评测对比报告",
        "",
        (
            f"- 基线版本：`{baseline.metadata.label}` / "
            f"`{baseline.metadata.git_commit[:8]}`"
            f"{'（工作区有未提交改动）' if baseline.metadata.git_dirty else ''}"
        ),
        (
            f"- 候选版本：`{candidate.metadata.label}` / "
            f"`{candidate.metadata.git_commit[:8]}`"
            f"{'（工作区有未提交改动）' if candidate.metadata.git_dirty else ''}"
        ),
        f"- 共有用例：{len(shared_ids)}",
        "",
        "## 总体对比",
        "",
        "| 指标 | 基线版本 | 候选版本 | 变化 |",
        "|---|---:|---:|---:|",
        "| 结构门禁通过数 | "
        f"{sum(result.deterministic.passed for result in baseline.results)} | "
        f"{sum(result.deterministic.passed for result in candidate.results)} | - |",
        (
            "| 核心用例平均质量分 | "
            f"{_display(baseline_core_quality)} | "
            f"{_display(candidate_core_quality)} | "
            f"{_delta(candidate_core_quality, baseline_core_quality)} |"
        ),
        (
            "| 平均耗时（秒） | "
            f"{baseline.summary.average_duration_seconds:.2f} | "
            f"{candidate.summary.average_duration_seconds:.2f} | "
            f"{_delta(candidate.summary.average_duration_seconds, baseline.summary.average_duration_seconds)} |"
        ),
        (
            "| 平均有效来源数 | "
            f"{baseline.summary.average_sources:.2f} | "
            f"{candidate.summary.average_sources:.2f} | "
            f"{_delta(candidate.summary.average_sources, baseline.summary.average_sources)} |"
        ),
        (
            "| 平均反思轮次 | "
            f"{baseline.summary.average_iterations:.2f} | "
            f"{candidate.summary.average_iterations:.2f} | "
            f"{_delta(candidate.summary.average_iterations, baseline.summary.average_iterations)} |"
        ),
        (
            "| 总Token | "
            f"{baseline.summary.total_tokens} | {candidate.summary.total_tokens} | "
            f"{candidate.summary.total_tokens - baseline.summary.total_tokens:+d} |"
        ),
        (
            "| 估算总成本（美元） | "
            f"{_display(baseline.summary.total_estimated_cost_usd)} | "
            f"{_display(candidate.summary.total_estimated_cost_usd)} | "
            f"{_delta(candidate.summary.total_estimated_cost_usd, baseline.summary.total_estimated_cost_usd)} |"
        ),
        "",
        "## 分用例对比",
        "",
        "| 用例 | 集合 | 基线结构 | 候选结构 | 基线质量 | 候选质量 | 质量变化 | Token变化 | 耗时变化 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]

    for case_id in shared_ids:
        before = baseline_results[case_id]
        after = candidate_results[case_id]
        before_quality = before.audited_quality_score
        after_quality = after.audited_quality_score
        lines.append(
            f"| {case_id} | {'核心' if before.suite == 'core' else 'Smoke'} | "
            f"{'通过' if before.deterministic.passed else '失败'} | "
            f"{'通过' if after.deterministic.passed else '失败'} | "
            f"{_display(before_quality)} | {_display(after_quality)} | "
            f"{_delta(after_quality, before_quality)} | "
            f"{after.usage.total_tokens - before.usage.total_tokens:+d} | "
            f"{after.duration_seconds - before.duration_seconds:+.2f}s |"
        )

    missing = sorted(baseline_results.keys() ^ candidate_results.keys())
    warnings = []
    if baseline.metadata.schema_version != candidate.metadata.schema_version:
        warnings.append("两次运行的评测Schema版本不同，质量分口径不可直接比较。")
    if baseline.metadata.cases_sha256 != candidate.metadata.cases_sha256:
        warnings.append("两次运行使用的用例文件SHA256不同。")
    if missing:
        warnings.append(
            "以下用例只存在于一侧，未进入逐项对比：" + ", ".join(missing)
        )
    if baseline.metadata.judge_model != candidate.metadata.judge_model:
        warnings.append("两次运行使用的裁判模型不同，Judge分数不可直接比较。")

    if warnings:
        lines.extend(
            [
                "",
                "## 注意事项",
                "",
                *(f"- {warning}" for warning in warnings),
            ]
        )

    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description="比较两次DeepResearch评测")
    parser.add_argument("baseline")
    parser.add_argument("candidate")
    parser.add_argument("--output", default="evals/results/comparison.md")
    args = parser.parse_args()

    report = build_report(load_run(Path(args.baseline)), load_run(Path(args.candidate)))
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(report, encoding="utf-8")
    print(report)
    print(f"对比报告: {output.resolve()}")


if __name__ == "__main__":
    main()
