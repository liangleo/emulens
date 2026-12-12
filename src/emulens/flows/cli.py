"""CLI entry point for declarative YAML flows."""

from __future__ import annotations

import argparse

from emulens.flows.runner import FlowError, run_flow


def main() -> None:
    parser = argparse.ArgumentParser(description="运行 EmuLens 声明式 YAML 流程")
    parser.add_argument("flow", help="流程 YAML 文件路径")
    parser.add_argument("--serial", required=True, help="ADB serial")
    parser.add_argument(
        "--var", action="append", default=[], metavar="KEY=VALUE", help="流程变量"
    )
    parser.add_argument(
        "--output-dir",
        default=None,
        help="报告与截图目录（默认 <EMULENS_OUTPUT_DIR>/flows）",
    )
    args = parser.parse_args()

    variables: dict[str, str] = {}
    for item in args.var:
        if "=" not in item:
            parser.error(f"--var 需要 KEY=VALUE 格式：{item}")
        key, value = item.split("=", 1)
        variables[key] = value

    try:
        report = run_flow(
            args.flow,
            serial=args.serial,
            variables=variables,
            output_dir=args.output_dir,
        )
    except FlowError as exc:
        print(f"流程失败：{exc}")
        raise SystemExit(1) from exc

    for step in report["steps"]:
        print(
            f'{step["index"]}\t{step["action"]}\t{step["status"]}\t'
            f'{step["duration_ms"]:.0f}ms'
        )
    print(f'流程 {report["status"]}，报告：{report["report_path"]}')
    if report["status"] != "success":
        print(f'失败：{report["error"]}')
        raise SystemExit(1)


if __name__ == "__main__":
    main()