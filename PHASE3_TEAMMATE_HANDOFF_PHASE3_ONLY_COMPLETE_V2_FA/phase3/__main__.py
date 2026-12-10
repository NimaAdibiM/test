import argparse
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from .audit import compare_ids, historic, inspect, split_audit, validation_baselines
from .contracts import read_json, require, write_json
from .synthetic import demo


def path_options(parser, *names):
    for name in names:
        parser.add_argument("--"+name, type=Path, required=True)


def config(path):
    if path is None:
        return {}
    cfg = read_json(path)
    require(isinstance(cfg, dict), "Config must be a JSON object")
    for k in ("phase1_keys", "phase2_keys"):
        if cfg.get(k):
            cfg[k] = str((path.parent/cfg[k]).resolve())
    return cfg


def main(args=None):
    cli = argparse.ArgumentParser(prog="python -m phase3")
    cmds = cli.add_subparsers(dest="command", required=True)
    pre = cmds.add_parser("preflight")
    path_options(pre, "root", "report")
    pre.add_argument("--raw-root", type=Path)
    pre.add_argument("--config", type=Path)
    pre.add_argument("--full", action="store_true")
    path_options(cmds.add_parser("check-handoff"), "root", "out")
    hist = cmds.add_parser("history")
    path_options(hist, "archive", "out")
    rec = cmds.add_parser("reconcile")
    path_options(rec, "phase1", "phase2", "out")
    for task in ("audit-split", "finalize-split", "validation-baselines"):
        sub = cmds.add_parser(task)
        path_options(sub, "root", "config", "out")
    path_options(cmds.add_parser("demo"), "out")
    opt = cli.parse_args(args)
    try:
        if opt.command == "preflight":
            require(not opt.report.exists(), "Use a new report path")
            try:
                cfg = config(opt.config)
            except (OSError, ValueError, TypeError) as exc:
                report = inspect(opt.root, {}, False, opt.raw_root)
                report["problems"].append("Invalid config: "+str(exc))
            else:
                report = inspect(opt.root, cfg, opt.full, opt.raw_root)
            write_json(opt.report, report)
            print(report["status"], opt.report)
            return 0 if report["status"] == "READY_FOR_SPLIT_AUDIT" else 2
        out = opt.out.resolve()
        require(not out.exists(), "Use a new output directory")
        out.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=out.parent) as temp:
            stage = Path(temp)/"stage"
            stage.mkdir()
            if opt.command == "demo":
                demo(stage)
            elif opt.command == "check-handoff":
                from .source_check import check
                receipt = check(opt.root)
                write_json(stage/"source_check.json", receipt)
                if receipt["handoff_mismatches"] or receipt["legacy_mismatches"]:
                    os.rename(stage, out)
                    return 2
            elif opt.command == "history":
                historic(opt.archive, stage)
            elif opt.command == "reconcile":
                _, _, diff, report = compare_ids(opt.phase1, opt.phase2)
                diff.to_csv(stage/"differences.csv", index=False, lineterminator="\n")
                write_json(stage/"reconciliation.json", report)
            elif opt.command == "validation-baselines":
                validation_baselines(opt.root, config(opt.config), stage)
            else:
                split_audit(opt.root, config(opt.config), stage, opt.command=="finalize-split")
            os.rename(stage, out)
        print(opt.command, out)
        return 0
    except (OSError, EOFError, ValueError, KeyError, TypeError, OverflowError) as exc:
        print(f"BLOCKED: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
