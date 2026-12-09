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

DEFAULT_GOLDEN_DIR = Path("eval/golden")
DEFAULT_MANIFEST_PATH = Path("data/sources.manifest.yaml")
DEFAULT_TOP_K = 5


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

    return parser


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
    run_with_retrieval_factory: (
        Callable[
            [Path, str | None, str | None, int | None, bool],
            RunEvaluationCliUseCase,
        ]
        | None
    ) = None,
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
            runner = run_with_retrieval_factory(
                args.manifest,
                args.embedding_model,
                args.embedding_version,
                args.embedding_dimensions,
                args.use_active_model,
            )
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

    return 2
