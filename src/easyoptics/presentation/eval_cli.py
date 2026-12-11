"""Command-line interface for EasyOptics evaluation (presentation layer)."""

import argparse
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import TextIO

from easyoptics.application.evaluation import (
    RunEvaluationCliUseCase,
    ValidateGoldenDatasetUseCase,
)
from easyoptics.application.hybrid_retrieval import (
    DEFAULT_CANDIDATES,
    DEFAULT_LEXICAL_WEIGHT,
    RerankInstruction,
    RetrievalMode,
    RetrievalSettings,
)
from easyoptics.application.regression import RegressionCheckUseCase
from easyoptics.application.reranking import DEFAULT_RERANK_CANDIDATES

DEFAULT_GOLDEN_DIR = Path("eval/golden")
DEFAULT_MANIFEST_PATH = Path("data/sources.manifest.yaml")
DEFAULT_TOP_K = 5
DEFAULT_REPORT_PATH = Path("eval/reports/pr.json")


def build_eval_parser() -> argparse.ArgumentParser:
    """Build the argument parser for `easyoptics-eval`."""
    parser = argparse.ArgumentParser(
        prog="easyoptics-eval",
        description="Golden dataset validation and evaluation CLI for EasyOptics.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    validate_parser = subparsers.add_parser(
        "validate-dataset",
        help="Validate golden dataset files against schema and source manifest.",
    )
    validate_parser.add_argument(
        "--golden-dir",
        type=Path,
        default=DEFAULT_GOLDEN_DIR,
        help="Directory containing golden dataset YAML files (default: eval/golden).",
    )
    validate_parser.add_argument(
        "--manifest",
        type=Path,
        default=DEFAULT_MANIFEST_PATH,
        help="Path to sources.manifest.yaml (default: data/sources.manifest.yaml).",
    )

    run_parser = subparsers.add_parser(
        "run",
        help="Run evaluation over validated golden questions and output JSON report.",
    )
    run_parser.add_argument(
        "--golden-dir",
        type=Path,
        default=DEFAULT_GOLDEN_DIR,
        help="Directory containing golden dataset YAML files (default: eval/golden).",
    )
    run_parser.add_argument(
        "--manifest",
        type=Path,
        default=DEFAULT_MANIFEST_PATH,
        help="Path to sources.manifest.yaml (default: data/sources.manifest.yaml).",
    )
    run_parser.add_argument(
        "--top-k",
        type=int,
        default=DEFAULT_TOP_K,
        help=(
            f"Maximum retrieved chunks considered per query (default: {DEFAULT_TOP_K})."
        ),
    )
    run_parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Optional file path to write the JSON report instead of stdout.",
    )
    run_parser.add_argument(
        "--embedding-model",
        type=str,
        default=None,
        help="Optional local Ollama embedding model name for vector retrieval.",
    )
    run_parser.add_argument(
        "--embedding-version",
        type=str,
        default=None,
        help="Optional embedding model version tag or digest.",
    )
    run_parser.add_argument(
        "--embedding-dimensions",
        type=int,
        default=None,
        help="Optional embedding vector dimensionality.",
    )
    run_parser.add_argument(
        "--repetitions",
        type=int,
        default=None,
        help=(
            "Run the evaluation N times and write one aggregated report with the "
            "median p95 latency and the fingerprint of the committed evaluated "
            "inputs. Fails if those inputs have uncommitted changes."
        ),
    )
    run_parser.add_argument(
        "--use-active-model",
        action="store_true",
        help="Query whichever embedding_model row is currently marked active.",
    )
    run_parser.add_argument(
        "--retrieval",
        choices=[mode.value for mode in RetrievalMode],
        default=RetrievalMode.VECTOR.value,
        help=(
            "Retrieval variant: vector (default), lexical, or hybrid (reciprocal "
            "rank fusion of both, k = 60)."
        ),
    )
    run_parser.add_argument(
        "--candidates",
        type=int,
        default=DEFAULT_CANDIDATES,
        help=(
            "Hybrid only: candidates taken from each retriever before the fusion "
            f"(default: {DEFAULT_CANDIDATES})."
        ),
    )
    run_parser.add_argument(
        "--lexical-weight",
        type=float,
        default=DEFAULT_LEXICAL_WEIGHT,
        help=(
            "Hybrid only: weight of the lexical ranking in the fusion; the vector "
            f"ranking weighs 1.0 (default: {DEFAULT_LEXICAL_WEIGHT})."
        ),
    )
    run_parser.add_argument(
        "--lexical-ts-config",
        choices=["english", "spanish", "simple"],
        default=None,
        help=(
            "Lexical and hybrid only: text search configuration applied to the "
            "question (default: spanish)."
        ),
    )
    run_parser.add_argument(
        "--answers",
        action="store_true",
        help=(
            "Also answer each question with the answer use case of the API and "
            "judge the faithfulness with the local LLM (#184). Needs a retriever."
        ),
    )
    run_parser.add_argument(
        "--rerank",
        action="store_true",
        help="Rerank the best candidates of the chosen retrieval with the local "
        "reranker model (#177).",
    )
    run_parser.add_argument(
        "--rerank-candidates",
        type=int,
        default=DEFAULT_RERANK_CANDIDATES,
        help=(
            "Rerank only: candidates reordered per question "
            f"(default: {DEFAULT_RERANK_CANDIDATES})."
        ),
    )
    run_parser.add_argument(
        "--rerank-instruction",
        choices=[item.value for item in RerankInstruction],
        default=RerankInstruction.DOMAIN.value,
        help="Rerank only: instruction given to the reranker (default: domain).",
    )

    check_parser = subparsers.add_parser(
        "check",
        help=(
            "Regression check for a PR: decide whether it needs a report and, if "
            "so, verify its fingerprint and the rules of EVALUATION.md 6.3."
        ),
    )
    check_parser.add_argument(
        "--changed-files",
        type=Path,
        required=True,
        help="File listing the paths changed by the PR, one per line.",
    )
    check_parser.add_argument(
        "--baseline",
        type=Path,
        required=True,
        help="Baseline JSON taken from the PR's base branch.",
    )
    check_parser.add_argument(
        "--config",
        type=Path,
        required=True,
        help="regression.yaml taken from the PR's base branch.",
    )
    check_parser.add_argument(
        "--report",
        type=Path,
        default=DEFAULT_REPORT_PATH,
        help=f"Aggregated report of the PR (default: {DEFAULT_REPORT_PATH}).",
    )
    check_parser.add_argument(
        "--repo",
        type=Path,
        default=Path("."),
        help="Checkout of the PR's last commit (default: current directory).",
    )

    return parser


def _execute_check(
    args: argparse.Namespace,
    factory: Callable[[Path], RegressionCheckUseCase] | None,
    out: TextIO,
    err: TextIO,
) -> int:
    if factory is None:
        err.write("ERROR: check command is not configured.\n")
        return 2
    try:
        changed = args.changed_files.read_text(encoding="utf-8").splitlines()
        outcome = factory(args.repo).execute(
            changed_paths=changed,
            report_path=args.repo / args.report,
            baseline_path=args.baseline,
            config_path=args.config,
        )
    except (OSError, RuntimeError, ValueError) as exc:
        err.write(f"ERROR: {exc}\n")
        return 1
    if not outcome.required:
        out.write("EVALUATION_NOT_REQUIRED no evaluated path changed\n")
        return 0
    if outcome.passed:
        out.write("EVALUATION_CHECK_PASSED\n")
        return 0
    out.write("EVALUATION_CHECK_FAILED\n")
    for violation in outcome.violations:
        out.write(f"VIOLATION {violation}\n")
    return 1


def execute_eval_cli(
    argv: Sequence[str] | None = None,
    *,
    validate_use_case: (
        ValidateGoldenDatasetUseCase
        | Callable[[Path], ValidateGoldenDatasetUseCase]
        | None
    ) = None,
    run_use_case: (
        RunEvaluationCliUseCase | Callable[[Path], RunEvaluationCliUseCase] | None
    ) = None,
    run_with_retrieval_factory: (Callable[..., RunEvaluationCliUseCase] | None) = None,
    check_use_case: Callable[[Path], RegressionCheckUseCase] | None = None,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
) -> int:
    """Parse arguments and execute the selected evaluation command."""
    out = sys.stdout if stdout is None else stdout
    err = sys.stderr if stderr is None else stderr

    parser = build_eval_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    if args.command == "validate-dataset":
        if validate_use_case is None:
            err.write("ERROR: validate-dataset command is not configured.\n")
            return 2
        use_case = (
            validate_use_case(args.manifest)
            if callable(validate_use_case)
            else validate_use_case
        )
        try:
            summary = use_case.execute(args.golden_dir)
        except ValueError as exc:
            err.write(f"ERROR: {exc}\n")
            return 1
        out.write(
            f"VALIDATED_DATASET total={summary.total_questions} "
            f"validated={summary.validated_questions} "
            f"drafts={summary.draft_questions} "
            f"retired_ids={summary.retired_ids_count}\n"
        )
        for category, count in summary.counts_by_category:
            out.write(f"CATEGORY {category}: {count}\n")
        return 0

    if args.command == "run":
        if run_with_retrieval_factory is not None:
            settings = RetrievalSettings(
                mode=RetrievalMode(args.retrieval),
                embedding_model=args.embedding_model,
                embedding_version=args.embedding_version,
                embedding_dimensions=args.embedding_dimensions,
                use_active_model=args.use_active_model,
                candidates=args.candidates,
                lexical_weight=args.lexical_weight,
                lexical_ts_config=args.lexical_ts_config,
                rerank=args.rerank,
                rerank_candidates=args.rerank_candidates,
                rerank_instruction=RerankInstruction(args.rerank_instruction),
            )
            try:
                runner = run_with_retrieval_factory(
                    args.manifest, settings, answers=args.answers
                )
            except ValueError as exc:
                err.write(f"ERROR: {exc}\n")
                return 2
        elif args.answers:
            err.write("ERROR: --answers is not configured.\n")
            return 2
        elif run_use_case is not None:
            runner = (
                run_use_case(args.manifest) if callable(run_use_case) else run_use_case
            )
        else:
            err.write("ERROR: run command is not configured.\n")
            return 2
        try:
            if args.repetitions is None:
                result = runner.execute(args.golden_dir, top_k=args.top_k)
            else:
                result = runner.execute(
                    args.golden_dir,
                    top_k=args.top_k,
                    repetitions=args.repetitions,
                )
        except (LookupError, RuntimeError, ValueError) as exc:
            err.write(f"ERROR: {exc}\n")
            return 1
        if args.output is not None:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(result.report_json + "\n", encoding="utf-8")
            out.write(f"REPORT_WRITTEN {args.output}\n")
        else:
            out.write(result.report_json + "\n")
        return 0

    if args.command == "check":
        return _execute_check(args, check_use_case, out, err)

    return 2
