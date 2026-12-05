"""恢复本次计数测试前备份的固化流程；重启后按原开机策略运行。"""
import argparse
from pathlib import Path
import json
from ai_robot import Program, Robot

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", default="AUTO")
    parser.add_argument("--backup", type=Path, required=True, help="自己的 before.json 备份路径")
    args = parser.parse_args()
    try:
        saved = json.loads(args.backup.read_text(encoding="utf-8-sig"))["program"]
        if saved is not None:
            program = Program.from_dict(saved["program"])
            loop = saved["loop"]
            enabled = saved["enabled"]
            if type(loop) is not bool or type(enabled) is not bool:
                raise ValueError("loop 和 enabled 须为布尔值")
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error(f"无法读取有效备份：{error}")
    with Robot(port=args.port) as robot:
        if saved is None:
            robot.program.clear()
        else:
            robot.program.save(program, loop=loop, autostart=enabled)
    print("已恢复固化内容和开机策略。按 RESET 或重新接电生效。")


if __name__ == "__main__":
    main()
