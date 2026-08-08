import argparse
import asyncio
import hashlib
import subprocess
import time
from datetime import datetime
from pathlib import Path

from src.backend import create_graph
from src.backend.config import Config

from .judge import judge_result
from .models import (
    CaseResult,
    DeterministicScore,
    EvalCase,
    EvalRun,
    RunMetadata,
    RunSummary,
    ReflectionSnapshot,
    SearchQuerySnapshot,
    SourceSnapshot,
)
from .reporting import write_report_bundle
from .scoring import score_result
from .usage import UsageTracker


def load_cases(path: Path) -> list[EvalCase]:
    cases = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        try:
            cases.append(EvalCase.model_validate_json(line))
        except Exception as exc:
            raise ValueError(f"{path}:{line_number} 不是有效评测用例") from exc
    if not cases:
        raise ValueError(f"评测文件为空: {path}")
    return cases


def _git_commit() -> str:
    return subprocess.check_output(
        ["git", "rev-parse", "HEAD"],
        text=True,
        encoding="utf-8",
    ).strip()


def _workspace_state() -> tuple[bool, str]:
    status = subprocess.check_output(
        ["git", "status", "--porcelain=v1"],
        text=True,
        encoding="utf-8",
    )
    digest = hashlib.sha256()
    digest.update(
        subprocess.check_output(["git", "diff", "--binary", "HEAD"])
    )
    untracked = subprocess.check_output(
        ["git", "ls-files", "--others", "--exclude-standard", "-z"]
    ).split(b"\0")
    for raw_path in sorted(path for path in untracked if path):
        path = Path(raw_path.decode("utf-8"))
        if not path.is_file():
            continue
        digest.update(raw_path)
        digest.update(path.read_bytes())
    return bool(status.strip()), digest.hexdigest()


def _empty_score() -> DeterministicScore:
    return DeterministicScore(
        report_present=False,
        source_count_in_range=False,
        has_citations=False,
        citations_valid=False,
        source_utilization=0,
        evidence_integrity=False,
        iteration_within_limit=True,
        cited_source_ids=[],
        invalid_citation_ids=[],
        required_domain_coverage=0,
        missing_required_domains=[],
        score=0,
        passed=False,
    )


async def run_case(
    case: EvalCase,
    judge_enabled: bool,
    judge_model: str,
    input_cost_per_million: float | None = None,
    output_cost_per_million: float | None = None,
) -> CaseResult:
    started = time.perf_counter()
    print(f"\n=== [{case.id}] {case.query} ===")
    usage_tracker = UsageTracker()
    try:
        result = {
            "user_query": case.query,
            "search_queries": [],
            "search_results": [],
            "final_report": "",
            "is_sufficient": False,
            "missing_aspects": [],
            "iteration": 0,
        }
        search_queries: list[SearchQuerySnapshot] = []
        reflections: list[ReflectionSnapshot] = []
        async for update in create_graph().astream(
            result,
            config={"callbacks": [usage_tracker]},
            stream_mode="updates",
        ):
            if not isinstance(update, dict):
                continue
            for node_name, values in update.items():
                if not isinstance(values, dict):
                    continue
                result.update(values)
                if node_name == "plan":
                    round_number = len(reflections) + 1
                    for item in values.get("search_queries", []):
                        if isinstance(item, dict) and item.get("query"):
                            search_queries.append(
                                SearchQuerySnapshot(
                                    query=item["query"],
                                    purpose=item.get("purpose", ""),
                                    round=round_number,
                                )
                            )
                elif node_name == "research" and values.get("search_queries"):
                    round_number = len(reflections) + 1
                    search_queries = [
                        item for item in search_queries if item.round != round_number
                    ]
                    for item in values["search_queries"]:
                        if isinstance(item, dict) and item.get("query"):
                            search_queries.append(
                                SearchQuerySnapshot(
                                    query=item["query"],
                                    purpose=item.get("purpose", ""),
                                    round=round_number,
                                )
                            )
                elif node_name == "reflect":
                    reflections.append(
                        ReflectionSnapshot(
                            round=values.get("iteration", len(reflections) + 1),
                            is_sufficient=values.get("is_sufficient", False),
                            missing_aspects=values.get("missing_aspects", []),
                        )
                    )
        report = result.get("final_report", "")
        if not isinstance(report, str):
            report = str(report)
        sources = [
            SourceSnapshot(
                source_id=source["source_id"],
                title=source["title"],
                url=source["url"],
                content=source.get("content", ""),
                has_evidence=source.get("has_evidence", False),
                agent_name=source.get("agent_name"),
                evidence_id=source.get("evidence_id"),
            )
            for source in result.get("search_results", [])
        ]
        iteration = result.get("iteration", 0)
        deterministic = score_result(case, report, sources, iteration)
        judge = None
        judge_error = None
        if judge_enabled:
            try:
                judge = await judge_result(case, report, sources, judge_model)
            except Exception as exc:
                judge_error = f"{type(exc).__name__}: {exc}"
        return CaseResult(
            case_id=case.id,
            query=case.query,
            category=case.category,
            rubric=case.rubric,
            min_sources=case.min_sources,
            max_sources=case.max_sources,
            tags=case.tags,
            suite=case.suite,
            required_domains=case.required_domains,
            search_queries=search_queries,
            reflections=reflections,
            agent_trace=result.get("agent_trace", []),
            missing_aspects=result.get("missing_aspects", []),
            duration_seconds=round(time.perf_counter() - started, 3),
            iteration=iteration,
            is_sufficient=result.get("is_sufficient", False),
            report=report,
            sources=sources,
            deterministic=deterministic,
            usage=usage_tracker.snapshot(
                len(search_queries),
                input_cost_per_million,
                output_cost_per_million,
            ),
            judge=judge,
            judge_error=judge_error,
        )
    except Exception as exc:
        return CaseResult(
            case_id=case.id,
            query=case.query,
            category=case.category,
            rubric=case.rubric,
            min_sources=case.min_sources,
            max_sources=case.max_sources,
            tags=case.tags,
            suite=case.suite,
            required_domains=case.required_domains,
            duration_seconds=round(time.perf_counter() - started, 3),
            iteration=0,
            is_sufficient=False,
            report="",
            sources=[],
            deterministic=_empty_score(),
            usage=usage_tracker.snapshot(
                0,
                input_cost_per_million,
                output_cost_per_million,
            ),
            error=f"{type(exc).__name__}: {exc}",
        )


def summarize(
    results: list[CaseResult],
    total_cases: int | None = None,
) -> RunSummary:
    planned = total_cases if total_cases is not None else len(results)
    completed = [result for result in results if result.error is None]
    judge_scores = [
        result.audited_quality_score
        for result in completed
        if result.audited_quality_score is not None
    ]
    core_results = [result for result in completed if result.suite == "core"]
    core_judge_scores = [
        result.audited_quality_score
        for result in core_results
        if result.audited_quality_score is not None
    ]
    costs = [
        result.usage.estimated_cost_usd
        for result in results
        if result.usage.estimated_cost_usd is not None
    ]

    def average(values: list[float]) -> float:
        return round(sum(values) / len(values), 3) if values else 0

    return RunSummary(
        total_cases=planned,
        completed_cases=len(completed),
        failed_cases=len(results) - len(completed),
        pending_cases=max(0, planned - len(results)),
        average_deterministic_score=average(
            [result.deterministic.score for result in completed]
        ),
        average_judge_score=average(judge_scores) if judge_scores else None,
        average_duration_seconds=average(
            [result.duration_seconds for result in completed]
        ),
        average_sources=average([float(len(result.sources)) for result in completed]),
        average_iterations=average([float(result.iteration) for result in completed]),
        total_llm_calls=sum(result.usage.llm_calls for result in results),
        total_search_queries=sum(result.usage.search_queries for result in results),
        total_input_tokens=sum(result.usage.input_tokens for result in results),
        total_output_tokens=sum(result.usage.output_tokens for result in results),
        total_tokens=sum(result.usage.total_tokens for result in results),
        total_estimated_cost_usd=round(sum(costs), 6) if costs else None,
        smoke_cases=sum(result.suite == "smoke" for result in results),
        core_cases=sum(result.suite == "core" for result in results),
        core_average_quality_score=(
            average(core_judge_scores) if core_judge_scores else None
        ),
    )


async def async_main(args: argparse.Namespace) -> None:
    cases_path = Path(args.cases).resolve()
    cases = load_cases(cases_path)
    suite = getattr(args, "suite", None)
    if suite:
        cases = [case for case in cases if case.suite == suite]
    if args.case:
        wanted = set(args.case)
        cases = [case for case in cases if case.id in wanted]
    if args.limit:
        cases = cases[: args.limit]
    if not cases:
        raise ValueError("筛选后没有需要执行的评测用例")

    judge_model = args.judge_model or Config.MODEL_NAME
    input_cost_per_million = getattr(args, "input_cost_per_million", None)
    output_cost_per_million = getattr(args, "output_cost_per_million", None)
    if (input_cost_per_million is None) != (output_cost_per_million is None):
        raise ValueError("输入和输出Token价格必须同时提供")
    git_dirty, workspace_sha256 = _workspace_state()
    output = Path(args.output)
    report_output = Path(args.report) if args.report else output.with_suffix(".md")
    output.parent.mkdir(parents=True, exist_ok=True)
    metadata = RunMetadata(
        label=args.label,
        created_at=datetime.now().astimezone().isoformat(timespec="seconds"),
        git_commit=_git_commit(),
        git_dirty=git_dirty,
        workspace_sha256=workspace_sha256,
        model_name=Config.MODEL_NAME,
        cases_file=str(cases_path),
        cases_sha256=hashlib.sha256(cases_path.read_bytes()).hexdigest(),
        judge_enabled=args.judge,
        judge_model=judge_model if args.judge else None,
        input_cost_per_million=input_cost_per_million,
        output_cost_per_million=output_cost_per_million,
    )
    total_cases = len(cases)
    results = []
    case_report_dir = report_output.parent / f"{report_output.stem}-cases"
    for index, case in enumerate(cases, 1):
        result = await run_case(
            case,
            args.judge,
            judge_model,
            input_cost_per_million,
            output_cost_per_million,
        )
        results.append(result)
        run = EvalRun(
            metadata=metadata,
            summary=summarize(results, total_cases),
            results=results,
        )
        output.write_text(run.model_dump_json(indent=2), encoding="utf-8")
        case_report_dir = write_report_bundle(run, report_output)
        print(
            f"[{index}/{total_cases}] [{case.id}] "
            f"gate={'pass' if result.deterministic.passed else 'fail'} "
            f"quality={result.audited_quality_score if result.judge else '-'} "
            f"time={result.duration_seconds:.1f}s error={result.error or '-'}"
        )
        print(
            "本题审阅稿: "
            f"{(case_report_dir / f'{case.id}.md').resolve()}"
        )

    run = EvalRun(
        metadata=metadata,
        summary=summarize(results, total_cases),
        results=results,
    )

    print(f"\n评测数据: {output.resolve()}")
    print(f"中文总览: {report_output.resolve()}")
    print(f"逐用例审阅稿: {case_report_dir.resolve()}")
    print(f"用例总数: {run.summary.total_cases}")
    print(f"成功完成: {run.summary.completed_cases}")
    print(f"执行失败: {run.summary.failed_cases}")
    print(
        "结构门禁通过: "
        f"{sum(result.deterministic.passed for result in run.results)}/"
        f"{len(run.results)}"
    )
    print(
        "平均研究质量得分: "
        f"{run.summary.average_judge_score if run.summary.average_judge_score is not None else '未启用'}"
    )
    print(f"平均耗时: {run.summary.average_duration_seconds:.2f}秒")
    print(f"平均有效来源数: {run.summary.average_sources:.2f}")
    print(f"平均反思轮次: {run.summary.average_iterations:.2f}")


def main() -> None:
    parser = argparse.ArgumentParser(description="运行DeepResearch端到端评测")
    parser.add_argument("--cases", default="evals/cases.jsonl")
    parser.add_argument("--output", default="evals/results/current.json")
    parser.add_argument("--report", help="中文Markdown报告路径，默认与JSON同名")
    parser.add_argument("--label", default="current")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--suite", choices=("smoke", "core"), help="只运行指定用例集合")
    parser.add_argument("--case", action="append", help="只运行指定case id，可重复")
    parser.add_argument("--judge", action="store_true", help="启用可选LLM语义裁判")
    parser.add_argument("--judge-model", help="裁判模型，默认与被测模型一致")
    parser.add_argument("--input-cost-per-million", type=float, help="每百万输入Token价格（美元）")
    parser.add_argument("--output-cost-per-million", type=float, help="每百万输出Token价格（美元）")
    asyncio.run(async_main(parser.parse_args()))


if __name__ == "__main__":
    main()
