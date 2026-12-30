import argparse
import json
import logging
import os
import shutil
import subprocess
import sys
from pathlib import Path

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger(__name__)

DEFAULT_RESTART_COUNT = 3
DEFAULT_RESTART_INTERVAL = 1  # minutes
DEFAULT_MULTIPLE_INSTANCES = "IgnoreNew"
DEFAULT_RUN_LEVEL = "Limited"


class TaskSpecError(ValueError):
    """Raised when requested task parameters are invalid."""


def _ps_quote(value: str) -> str:
    """Quote a value as a PowerShell single-quoted string literal."""
    return "'" + str(value).replace("'", "''") + "'"


def _normalize_user(value) -> str:
    """Compare users by account name, ignoring domain prefix and case."""
    return str(value or "").rsplit("\\", 1)[-1].casefold()


def _format_minutes(value: int) -> str:
    return str(max(0, int(value)))


class TaskManager:
    """Manage Windows Scheduled Tasks via the PowerShell ScheduledTasks module."""

    @staticmethod
    def _run_powershell(command):
        """Execute a PowerShell command and return (returncode, stdout, stderr)."""
        pwsh = shutil.which("pwsh")
        if not pwsh:
            return 1, "", "pwsh not found on PATH"
        result = subprocess.run(
            [pwsh, "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", command],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="ignore",
        )
        return result.returncode, result.stdout or "", result.stderr or ""

    @staticmethod
    def _resolve_user(user) -> str:
        if user:
            return str(user)
        username = os.environ.get("USERNAME", "")
        if not username:
            raise TaskSpecError("Cannot resolve current user; pass --user")
        domain = os.environ.get("USERDOMAIN", "")
        return f"{domain}\\{username}" if domain else username

    @staticmethod
    def _build_task_definition(
        task_name,
        exe_path,
        args_str=None,
        workdir=None,
        trigger_type="daily",
        time_str=None,
        days_str=None,
        user=None,
        description=None,
        hidden=False,
        battery_restrictions=False,
        time_limit=0,
        restart_count=DEFAULT_RESTART_COUNT,
        restart_interval=DEFAULT_RESTART_INTERVAL,
        multiple_instances=DEFAULT_MULTIPLE_INSTANCES,
        run_level=DEFAULT_RUN_LEVEL,
    ):
        """Validate inputs and return (powershell_command, expected_task_fields)."""
        if not task_name:
            raise TaskSpecError("Task name is required")

        exe_p = Path(exe_path).expanduser().absolute()
        if not exe_p.exists():
            raise TaskSpecError(f"Executable does not exist: {exe_p}")

        if trigger_type in ("daily", "weekly") and not time_str:
            raise TaskSpecError("--time is required for daily/weekly triggers (format: HH:MM)")
        if trigger_type == "weekly" and not days_str:
            raise TaskSpecError("--days is required for weekly trigger (e.g., Mon,Tue,Wed)")

        workdir_p = Path(workdir).expanduser().absolute() if workdir else exe_p.parent
        current_user = TaskManager._resolve_user(user)

        # Build action
        action_parts = [f"-Execute {_ps_quote(exe_p)}"]
        if args_str:
            action_parts.append(f"-Argument {_ps_quote(args_str)}")
        action_parts.append(f"-WorkingDirectory {_ps_quote(workdir_p)}")
        action_cmd = f"New-ScheduledTaskAction {' '.join(action_parts)}"

        # Build trigger
        trigger_user = None
        if trigger_type == "daily":
            trigger_cmd = f"New-ScheduledTaskTrigger -Daily -At {_ps_quote(time_str)}"
            trigger_class = "MSFT_TaskDailyTrigger"
        elif trigger_type == "weekly":
            day_map = {
                "Mon": "Monday", "Tue": "Tuesday", "Wed": "Wednesday",
                "Thu": "Thursday", "Fri": "Friday", "Sat": "Saturday", "Sun": "Sunday",
            }
            days = []
            for raw_day in days_str.split(","):
                day = raw_day.strip()
                if day in day_map:
                    days.append(day_map[day])
                elif day in day_map.values():
                    days.append(day)
                else:
                    raise TaskSpecError(f"Invalid day: {day}")
            trigger_cmd = (
                f"New-ScheduledTaskTrigger -Weekly -At {_ps_quote(time_str)} "
                f"-DaysOfWeek {','.join(days)}"
            )
            trigger_class = "MSFT_TaskWeeklyTrigger"
        elif trigger_type == "logon":
            trigger_cmd = f"New-ScheduledTaskTrigger -AtLogOn -User {_ps_quote(current_user)}"
            trigger_class = "MSFT_TaskLogonTrigger"
            trigger_user = current_user
        else:
            raise TaskSpecError(f"Unsupported trigger type: {trigger_type}")

        # Build settings with safe defaults: battery-friendly, no execution timeout,
        # restart on failure, ignore duplicate instances.
        settings_parts = ["New-ScheduledTaskSettingsSet"]
        if not battery_restrictions:
            settings_parts.append("-AllowStartIfOnBatteries")
            settings_parts.append("-DontStopIfGoingOnBatteries")
        settings_parts.append(
            f"-ExecutionTimeLimit (New-TimeSpan -Minutes {_format_minutes(time_limit)})"
        )
        settings_parts.append(f"-RestartCount {int(restart_count)}")
        settings_parts.append(
            f"-RestartInterval (New-TimeSpan -Minutes {_format_minutes(restart_interval)})"
        )
        settings_parts.append(f"-MultipleInstances {multiple_instances}")
        if hidden:
            settings_parts.append("-Hidden")
        settings_cmd = " ".join(settings_parts)

        principal_cmd = (
            f"New-ScheduledTaskPrincipal -UserId {_ps_quote(current_user)} "
            f"-LogonType Interactive -RunLevel {run_level}"
        )

        args_for_register = [
            "-TaskName", _ps_quote(task_name),
            "-Action $action",
            "-Trigger $trigger",
            "-Settings $settings",
            "-Principal $principal",
            "-Force",
        ]
        if description:
            args_for_register.extend(["-Description", _ps_quote(description)])
        register_cmd = f"Register-ScheduledTask {' '.join(args_for_register)} | Out-Null"

        ps_command = (
            "$ErrorActionPreference = 'Stop'; "
            f"$action = {action_cmd}; "
            f"$trigger = {trigger_cmd}; "
            f"$settings = {settings_cmd}; "
            f"$principal = {principal_cmd}; "
            f"{register_cmd}"
        )

        spec = {
            "TaskName": task_name,
            "ActionCount": 1,
            "TriggerCount": 1,
            "Execute": str(exe_p),
            "Arguments": args_str or "",
            "WorkingDirectory": str(workdir_p),
            "TriggerClass": trigger_class,
            "PrincipalUserId": current_user,
            "LogonType": "Interactive",
            "RunLevel": run_level,
            "Enabled": True,
            "DisallowStartIfOnBatteries": bool(battery_restrictions),
            "StopIfGoingOnBatteries": bool(battery_restrictions),
            "ExecutionTimeMinutes": max(0, int(time_limit)),
            "RestartCount": int(restart_count),
            "RestartIntervalMinutes": max(0, int(restart_interval)),
            "MultipleInstances": multiple_instances,
            "Hidden": bool(hidden),
        }
        if description is not None:
            spec["Description"] = description
        if trigger_user is not None:
            spec["TriggerUserId"] = trigger_user

        return ps_command, spec

    @staticmethod
    def get_task(task_name):
        """Return task fields used by ensure_task, or None when the task is missing."""
        ps_command = (
            "$ErrorActionPreference = 'Stop'; "
            f"$t = Get-ScheduledTask -TaskName {_ps_quote(task_name)} -ErrorAction SilentlyContinue; "
            "if ($null -eq $t) { Write-Output 'null'; exit 0 }; "
            "$a = @($t.Actions); $tr = @($t.Triggers); $s = $t.Settings; $p = $t.Principal; "
            "$execLimit = [string]$s.ExecutionTimeLimit; "
            "$execMinutes = if ($execLimit) { [int][System.Xml.XmlConvert]::ToTimeSpan($execLimit).TotalMinutes } else { 0 }; "
            "$restartLimit = [string]$s.RestartInterval; "
            "$restartMinutes = if ($restartLimit) { [int][System.Xml.XmlConvert]::ToTimeSpan($restartLimit).TotalMinutes } else { 0 }; "
            "$triggerClass = if ($tr.Count -gt 0 -and $tr[0].CimClass) { [string]$tr[0].CimClass.CimClassName } else { $null }; "
            "$triggerUser = if ($tr.Count -gt 0) { [string]$tr[0].UserId } else { $null }; "
            "$execute = if ($a.Count -gt 0) { [string]$a[0].Execute } else { $null }; "
            "$arguments = if ($a.Count -gt 0) { [string]$a[0].Arguments } else { $null }; "
            "$workingDir = if ($a.Count -gt 0) { [string]$a[0].WorkingDirectory } else { $null }; "
            "[pscustomobject]@{ "
            "TaskName = [string]$t.TaskName; "
            "Description = [string]$t.Description; "
            "ActionCount = $a.Count; "
            "TriggerCount = $tr.Count; "
            "Execute = $execute; "
            "Arguments = $arguments; "
            "WorkingDirectory = $workingDir; "
            "TriggerClass = $triggerClass; "
            "TriggerUserId = $triggerUser; "
            "PrincipalUserId = [string]$p.UserId; "
            "LogonType = [string]$p.LogonType; "
            "RunLevel = [string]$p.RunLevel; "
            "Enabled = [bool]$s.Enabled; "
            "DisallowStartIfOnBatteries = [bool]$s.DisallowStartIfOnBatteries; "
            "StopIfGoingOnBatteries = [bool]$s.StopIfGoingOnBatteries; "
            "ExecutionTimeMinutes = $execMinutes; "
            "RestartCount = [int]$s.RestartCount; "
            "RestartIntervalMinutes = $restartMinutes; "
            "MultipleInstances = [string]$s.MultipleInstances; "
            "Hidden = [bool]$s.Hidden "
            "} | ConvertTo-Json -Depth 5 -Compress"
        )
        returncode, stdout, stderr = TaskManager._run_powershell(ps_command)
        if returncode != 0:
            logger.error(f"[X] Failed to query task '{task_name}': {stderr or stdout}")
            raise RuntimeError(f"Failed to query task '{task_name}': {stderr or stdout}")
        if not stdout.strip():
            return None
        try:
            return json.loads(stdout)
        except json.JSONDecodeError as e:
            raise RuntimeError(f"Failed to parse task details for '{task_name}': {e}") from e

    @staticmethod
    def _task_matches(existing: dict, expected: dict) -> bool:
        if not existing:
            return False

        user_keys = {"PrincipalUserId", "TriggerUserId"}
        path_keys = {
            "TaskName", "Execute", "WorkingDirectory", "TriggerClass",
            "MultipleInstances", "LogonType", "RunLevel", "Description",
        }
        for key, want in expected.items():
            have = existing.get(key)
            if key in user_keys:
                if _normalize_user(have) != _normalize_user(want):
                    return False
            elif key in path_keys:
                if str(have or "").casefold() != str(want or "").casefold():
                    return False
            elif key == "Arguments":
                if (have or "") != (want or ""):
                    return False
            elif isinstance(want, bool):
                if bool(have) is not want:
                    return False
            elif isinstance(want, int):
                if int(have or 0) != want:
                    return False
            elif have != want:
                return False
        return True

    @staticmethod
    def ensure_task(task_name, **kwargs):
        """Ensure a task matches its expected definition.

        Returns "configured", "already-configured", or None on failure.
        """
        try:
            ps_command, spec = TaskManager._build_task_definition(
                task_name=task_name, **kwargs
            )
            existing = TaskManager.get_task(task_name)
        except (TaskSpecError, RuntimeError) as e:
            logger.error(f"[X] {e}")
            return None

        if existing and TaskManager._task_matches(existing, spec):
            logger.info(f"[=] Task '{task_name}' already configured ")
            return "already-configured"

        returncode, stdout, stderr = TaskManager._run_powershell(ps_command)
        if returncode == 0:
            logger.info(f"[+] Task '{task_name}' added successfully ")
            return "configured"
        logger.error(f"[X] Failed to add task: {stderr or stdout}")
        return None

    @staticmethod
    def add_task(
        task_name,
        exe_path,
        args_str=None,
        workdir=None,
        trigger_type="daily",
        time_str=None,
        days_str=None,
        user=None,
        description=None,
        hidden=False,
        battery_restrictions=False,
        time_limit=0,
        restart_count=DEFAULT_RESTART_COUNT,
        restart_interval=DEFAULT_RESTART_INTERVAL,
        multiple_instances=DEFAULT_MULTIPLE_INSTANCES,
        run_level=DEFAULT_RUN_LEVEL,
    ):
        """Register or update a scheduled task. Returns True on success."""
        try:
            ps_command, _ = TaskManager._build_task_definition(
                task_name=task_name,
                exe_path=exe_path,
                args_str=args_str,
                workdir=workdir,
                trigger_type=trigger_type,
                time_str=time_str,
                days_str=days_str,
                user=user,
                description=description,
                hidden=hidden,
                battery_restrictions=battery_restrictions,
                time_limit=time_limit,
                restart_count=restart_count,
                restart_interval=restart_interval,
                multiple_instances=multiple_instances,
                run_level=run_level,
            )
        except TaskSpecError as e:
            logger.error(f"[X] {e}")
            return False

        returncode, stdout, stderr = TaskManager._run_powershell(ps_command)
        if returncode == 0:
            logger.info(f"[+] Task '{task_name}' added successfully ")
            return True
        logger.error(f"[X] Failed to add task: {stderr or stdout}")
        return False

    @staticmethod
    def remove_task(task_name, skip_confirm=False):
        """Remove a scheduled task. Returns True on success."""
        if not skip_confirm:
            confirm = input(f"[?] Are you sure you want to remove task '{task_name}'? (y/N): ")
            if confirm.lower() != "y":
                logger.info("[-] Cancelled")
                return False

        ps_command = (
            f"Unregister-ScheduledTask -TaskName {_ps_quote(task_name)} "
            "-Confirm:$false -ErrorAction SilentlyContinue"
        )
        returncode, stdout, stderr = TaskManager._run_powershell(ps_command)
        if returncode == 0:
            logger.info(f"[-] Task '{task_name}' removed successfully ")
            return True
        logger.error(f"[X] Failed to remove task: {stderr or stdout}")
        return False

    @staticmethod
    def list_tasks(full=False):
        """List scheduled tasks."""
        ps_command = (
            "Get-ScheduledTask -TaskPath '\\' | "
            "Select-Object TaskName, State, Description | ConvertTo-Json -Depth 10"
        )
        returncode, stdout, stderr = TaskManager._run_powershell(ps_command)
        if returncode != 0:
            logger.error(f"[X] Failed to list tasks: {stderr or stdout}")
            return

        try:
            tasks = json.loads(stdout)
            if not tasks:
                tasks = []
            elif isinstance(tasks, dict):
                tasks = [tasks]

            logger.info(" Scheduled Tasks:")
            for task in tasks:
                name = task.get("TaskName", "Unknown")
                state = task.get("State", "Unknown")
                if full:
                    desc = task.get("Description", "")
                    logger.info(f"  - {name} [{state}] {desc}")
                else:
                    logger.info(f"  - {name} [{state}]")
        except json.JSONDecodeError:
            logger.warning("[!] No tasks found or failed to parse output")

    @staticmethod
    def show_task(task_name):
        """Show details of a specific task."""
        ps_command = (
            f"Get-ScheduledTask -TaskName {_ps_quote(task_name)} -ErrorAction SilentlyContinue | "
            "Select-Object TaskName, State, Description | ConvertTo-Json -Depth 10"
        )
        returncode, stdout, stderr = TaskManager._run_powershell(ps_command)
        if returncode != 0 or not stdout.strip():
            logger.error(f"[X] Task '{task_name}' not found")
            return

        try:
            task = json.loads(stdout)
            logger.info(f" Task: {task.get('TaskName')}")
            logger.info(f"   State: {task.get('State')}")
            logger.info(f"   Description: {task.get('Description', '(none)')}")
        except json.JSONDecodeError:
            logger.error("[X] Failed to parse task details")


def build_parser():
    parser = argparse.ArgumentParser(
        description="Windows Task Scheduler Manager",
        epilog="Tip: Use 'taskschd.msc' to open Task Scheduler GUI for manual verification",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    subparsers = parser.add_subparsers(dest="command", help="Command to execute")

    add_parser = subparsers.add_parser("add", help="Add or update a scheduled task")
    add_parser.add_argument("task_name", help="Name of the task")
    add_parser.add_argument("--exe", required=True, help="Path to executable")
    add_parser.add_argument("--args", help="Arguments for the executable")
    add_parser.add_argument("--workdir", help="Working directory (default: exe directory)")
    add_parser.add_argument(
        "--trigger", choices=["daily", "weekly", "logon"], default="daily",
        help="Trigger type (default: daily)",
    )
    add_parser.add_argument("--time", help="Execution time HH:MM (required for daily/weekly)")
    add_parser.add_argument("--days", help="Days for weekly trigger (e.g., Mon,Tue,Wed)")
    add_parser.add_argument(
        "--user", help="User for logon trigger and task principal (default: current user)",
    )
    add_parser.add_argument("--description", help="Task description")
    add_parser.add_argument(
        "--hidden", action="store_true", help="Hide the task from Task Scheduler UI",
    )
    add_parser.add_argument(
        "--battery-restrictions", action="store_true",
        help="Disallow start on battery and stop when switching to battery",
    )
    add_parser.add_argument(
        "--time-limit", type=int, default=0, metavar="MINUTES",
        help="Execution time limit in minutes (default: 0 = unlimited)",
    )
    add_parser.add_argument(
        "--restart-count", type=int, default=DEFAULT_RESTART_COUNT,
        help=f"Restart count on failure (default: {DEFAULT_RESTART_COUNT})",
    )
    add_parser.add_argument(
        "--restart-interval", type=int, default=DEFAULT_RESTART_INTERVAL, metavar="MINUTES",
        help=f"Restart interval in minutes (default: {DEFAULT_RESTART_INTERVAL})",
    )
    add_parser.add_argument(
        "--multiple-instances", choices=["Parallel", "Queue", "IgnoreNew", "StopExisting"],
        default=DEFAULT_MULTIPLE_INSTANCES,
        help=f"Multiple instances policy (default: {DEFAULT_MULTIPLE_INSTANCES})",
    )
    add_parser.add_argument(
        "--run-level", choices=["Limited", "Highest"], default=DEFAULT_RUN_LEVEL,
        help=f"Task run level (default: {DEFAULT_RUN_LEVEL})",
    )
    add_parser.add_argument(
        "--ensure", action="store_true",
        help="Skip registration when the existing task already matches",
    )

    remove_parser = subparsers.add_parser("remove", help="Remove a scheduled task")
    remove_parser.add_argument("task_name", help="Name of the task")
    remove_parser.add_argument("--yes", action="store_true", help="Skip confirmation")

    list_parser = subparsers.add_parser("list", help="List scheduled tasks")
    list_parser.add_argument("--full", action="store_true", help="Show full details")

    show_parser = subparsers.add_parser("show", help="Show task details")
    show_parser.add_argument("task_name", help="Name of the task")

    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "add":
        kwargs = dict(
            exe_path=args.exe,
            args_str=args.args,
            workdir=args.workdir,
            trigger_type=args.trigger,
            time_str=args.time,
            days_str=args.days,
            user=args.user,
            description=args.description,
            hidden=args.hidden,
            battery_restrictions=args.battery_restrictions,
            time_limit=args.time_limit,
            restart_count=args.restart_count,
            restart_interval=args.restart_interval,
            multiple_instances=args.multiple_instances,
            run_level=args.run_level,
        )  # ensure_task accepts the same keyword arguments
        if args.ensure:
            return 0 if TaskManager.ensure_task(args.task_name, **kwargs) else 1
        return 0 if TaskManager.add_task(args.task_name, **kwargs) else 1
    if args.command == "remove":
        return 0 if TaskManager.remove_task(args.task_name, args.yes) else 1
    if args.command == "list":
        TaskManager.list_tasks(args.full)
        return 0
    if args.command == "show":
        TaskManager.show_task(args.task_name)
        return 0
    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
