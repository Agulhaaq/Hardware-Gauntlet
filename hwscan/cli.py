"""Command Line and GUI Interface for Hardware Gauntlet."""

import sys
import argparse
from hwscan import __version__, __app_name__
from hwscan.core.system_info import HardwareScannerEngine
from hwscan.reporters.console import ConsoleReporter
from hwscan.reporters.json_reporter import JSONReporter
from hwscan.reporters.markdown import MarkdownReporter
from hwscan.reporters.html_reporter import HTMLReporter
from hwscan.reporters.csv_reporter import CSVReporter


def main():
    import multiprocessing
    multiprocessing.freeze_support()

    parser = argparse.ArgumentParser(
        prog="hwscan",
        description=f"{__app_name__} v{__version__} - Universal Cross-Platform Hardware Scanner & Diagnostic Suite"
    )

    parser.add_argument(
        "-v", "--version",
        action="version",
        version=f"{__app_name__} v{__version__}"
    )

    parser.add_argument(
        "--gui",
        nargs="?",
        const="auto",
        choices=["auto", "webview", "tk"],
        help="Launch native desktop GUI application window (default when double-clicked)"
    )

    parser.add_argument(
        "--cli",
        action="store_true",
        help="Force terminal console output instead of GUI desktop window"
    )

    parser.add_argument(
        "--full",
        action="store_true",
        help="Run comprehensive scan displaying extended peripherals and subsystem telemetry"
    )

    parser.add_argument(
        "--json",
        nargs="?",
        const="-",
        metavar="FILE",
        help="Export scan results to JSON format (prints to stdout if no file is provided)"
    )

    parser.add_argument(
        "--html",
        nargs="?",
        const="hardware-report.html",
        metavar="FILE",
        help="Generate modern interactive HTML diagnostic report (default: hardware-report.html)"
    )

    parser.add_argument(
        "--markdown",
        nargs="?",
        const="hardware-report.md",
        metavar="FILE",
        help="Export scan results as GitHub Markdown report"
    )

    parser.add_argument(
        "--csv",
        nargs="?",
        const="hardware-report.csv",
        metavar="FILE",
        help="Export scan results to CSV format (default: hardware-report.csv, or '-' for stdout)"
    )

    parser.add_argument(
        "--bundle",
        nargs="?",
        const="HardwareGauntlet_Bundle.zip",
        metavar="FILE",
        help="Generate comprehensive diagnostic bundle ZIP archive (JSON, HTML, CSV, TXT, ENV)"
    )

    parser.add_argument(
        "--ephemeral",
        action="store_true",
        help="Run in pure ephemeral in-memory mode without writing configuration or state to disk"
    )

    parser.add_argument(
        "--web",
        action="store_true",
        help="Launch embedded web dashboard & multi-OS download center"
    )

    parser.add_argument(
        "--port",
        type=int,
        default=8080,
        help="Port for the embedded web server (default: 8080)"
    )

    parser.add_argument(
        "--host",
        type=str,
        default="127.0.0.1",
        help="Host address for the web server (default: 127.0.0.1; use 0.0.0.0 for LAN access)"
    )

    parser.add_argument(
        "--token",
        type=str,
        default=None,
        help="Security authorization token for the embedded web portal API"
    )

    parser.add_argument(
        "--anonymize",
        action="store_true",
        help="Sanitize and redact sensitive PII (hostnames, MAC addresses, private paths) in diagnostic exports"
    )

    parser.add_argument(
        "--purge-data",
        action="store_true",
        help="Right to Erasure: purge all local settings and crash dumps from disk"
    )

    parser.add_argument(
        "--privacy",
        action="store_true",
        help="Display the official Hardware Gauntlet Privacy & Local Data Guarantee"
    )

    parser.add_argument(
        "--health",
        action="store_true",
        help="Check health score only and exit with code 0 (passed) or 1 (critical warnings)"
    )

    parser.add_argument(
        "--controls-status",
        action="store_true",
        help="Display the current status of all manual governance controls and safety toggles"
    )

    parser.add_argument(
        "--control",
        nargs="?",
        const="",
        metavar="KEY=VAL",
        help="View or update a manual governance setting (e.g. --control allow_stress_engine=on)"
    )

    parser.add_argument(
        "--kill-switch",
        action="store_true",
        help="Emergency Master Kill Switch: instantly halt all automated, background, and network operations"
    )

    parser.add_argument(
        "--resume-controls",
        action="store_true",
        help="Deactivate Master Kill Switch and restore manual control policy enforcement"
    )

    parser.add_argument(
        "--multi-instance",
        action="store_true",
        help="Allow multiple concurrent instances of Hardware Gauntlet to run simultaneously"
    )

    parser.add_argument(
        "--cleanup-confirm",
        action="store_true",
        help="Confirm and permit file deletions during storage and developer cache cleanups (disables dry-run)"
    )

    args = parser.parse_args()

    if args.controls_status:
        from hwscan.core.governance import format_status_table
        print(format_status_table())
        return

    if args.kill_switch:
        from hwscan.core.governance import trigger_kill_switch
        success, msg = trigger_kill_switch(source="manual_cli")
        if success:
            print(f"[OK] {msg}")
            return
        print(f"[!] {msg}", file=sys.stderr)
        sys.exit(1)

    if args.resume_controls:
        from hwscan.core.governance import resume_from_kill_switch
        success, msg = resume_from_kill_switch(source="manual_cli")
        if success:
            print(f"[OK] {msg}")
            return
        print(f"[!] {msg}", file=sys.stderr)
        sys.exit(1)

    if args.control is not None:
        from hwscan.core.governance import save_control_setting, get_governance_status
        ctrl_arg = args.control.strip()
        if "=" in ctrl_arg:
            k, v = ctrl_arg.split("=", 1)
            k = k.strip()
            v_lower = v.strip().lower()
            true_vals = {"true", "1", "yes", "on"}
            false_vals = {"false", "0", "no", "off"}
            if v_lower in true_vals:
                val = True
            elif v_lower in false_vals:
                val = False
            else:
                print(
                    f"[!] Invalid value '{v.strip()}' for '{k}'. "
                    "Allowed values: true/false, 1/0, yes/no, on/off.",
                    file=sys.stderr,
                )
                sys.exit(1)
            success, msg = save_control_setting(k, val, source="manual_cli")
            print(f"[{'OK' if success else '!'}] {msg}")
            if not success:
                sys.exit(1)
        elif ctrl_arg:
            st = get_governance_status()["controls"]
            if ctrl_arg in st:
                print(f"{ctrl_arg}: {st[ctrl_arg]}")
            else:
                print(f"[!] Unknown governance setting: '{ctrl_arg}'")
                sys.exit(1)
        else:
            from hwscan.core.governance import format_status_table
            print(format_status_table())
        return

    if args.multi_instance:
        from hwscan.core.governance import set_runtime_override
        set_runtime_override("allow_single_instance_lock", False)

    if args.cleanup_confirm:
        from hwscan.core.governance import is_kill_switch_active, set_runtime_override
        try:
            kill_active = is_kill_switch_active()
        except Exception:
            kill_active = True
        if kill_active:
            print("[BLOCKED] Master Kill Switch is active — cleanup cannot be unlocked (--cleanup-confirm blocked).")
            sys.exit(1)
        set_runtime_override("require_cleanup_dry_run", False)

    if args.privacy:
        from hwscan.core.privacy import get_privacy_statement
        print(get_privacy_statement())
        return

    if args.purge_data:
        from hwscan.core.privacy import purge_local_data
        res = purge_local_data()
        if res["success"]:
            print(f"[✓] Data purged successfully. Removed {res['purged_count']} items from {res['directory']}.")
            return
        else:
            print(f"[!] Warning: Failed to purge some items: {res['error']}")
            sys.exit(1)

    if args.ephemeral:
        from hwscan.core.user_settings import set_ephemeral_mode
        set_ephemeral_mode(True)

    # Web Server Mode
    if args.web:
        if not (1 <= args.port <= 65535):
            print(f"[!] Error: Invalid port '{args.port}'. Port must be an integer between 1 and 65535.")
            sys.exit(1)
        from hwscan.web.server import start_server
        try:
            start_server(host=args.host, port=args.port, auth_token=args.token)
        except Exception as ex:
            print(f"[!] Web server failed to start: {ex}")
            sys.exit(1)
        return

    # Desktop GUI Mode:
    # Triggered if --gui is provided, OR if no arguments are passed and stdin is not a pipe/redirect
    should_launch_gui = bool(args.gui)
    if len(sys.argv) == 1 and not args.cli:
        should_launch_gui = True

    if should_launch_gui and not (args.cli or args.json or args.html or args.markdown or args.csv or args.bundle or args.health or args.full):
        from hwscan.gui import launch_gui
        engine_choice = args.gui if args.gui in ("auto", "webview", "tk") else "auto"
        launch_gui(prefer_engine=engine_choice)
        return

    # Execute Hardware Scan
    engine = HardwareScannerEngine()
    report = engine.run_full_scan()

    # Health check mode
    if args.health:
        status_label = getattr(report, "health_status", "") or (
            "HEALTHY" if report.health_score >= 85 else ("ATTENTION" if report.health_score >= 70 else "CRITICAL")
        )
        print(f"Hardware Health Score: {report.health_score}/100 ({status_label})")
        has_critical = any(w.level == "CRITICAL" for w in report.warnings)
        sys.exit(1 if has_critical or report.health_score < 70 else 0)

    # Output exports
    handled_output = False
    anon = getattr(args, "anonymize", False)

    if args.json:
        reporter = JSONReporter()
        if args.json == "-":
            print(reporter.to_json(report, anonymize=anon))
        else:
            reporter.write_file(report, args.json, anonymize=anon)
            print(f"[✓] JSON report saved to: {args.json}")
        handled_output = True

    if args.html:
        reporter = HTMLReporter()
        reporter.write_file(report, args.html, anonymize=anon)
        print(f"[✓] Interactive HTML report generated: {args.html}")
        handled_output = True

    if args.markdown:
        reporter = MarkdownReporter()
        reporter.write_file(report, args.markdown, anonymize=anon)
        print(f"[✓] Markdown report generated: {args.markdown}")
        handled_output = True

    if args.csv:
        reporter = CSVReporter()
        if args.csv == "-":
            print(reporter.to_csv(report, anonymize=anon))
        else:
            reporter.write_file(report, args.csv, anonymize=anon)
            print(f"[✓] CSV report saved to: {args.csv}")
        handled_output = True

    if args.bundle:
        from hwscan.reporters.bundle import DiagnosticBundleReporter
        reporter = DiagnosticBundleReporter()
        bundle_file = reporter.create_bundle(report, output_zip=args.bundle, anonymize=anon)
        print(f"[✓] Complete diagnostic bundle archive generated: {bundle_file}")
        handled_output = True

    # Terminal rendering
    if not handled_output or (args.html and not args.json and not args.csv and not args.bundle) or (args.markdown and not args.json and not args.csv and not args.bundle) or args.cli or args.full:
        reporter = ConsoleReporter()
        reporter.render(report, full=args.full, anonymize=anon)


if __name__ == "__main__":
    main()
