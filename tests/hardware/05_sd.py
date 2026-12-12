"""显式运行SDMMC只读探测；不挂载、写文件或格式化SD卡。"""
import argparse
import json
import sys

from ai_robot import Robot

CLK, CMD, D0, D1, D2, D3, CD = 1, 8, 13, 2, 9, 12, 5
FREQUENCY_KHZ = 20000


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", required=True)
    parser.add_argument("--run", action="store_true", help="连接指定设备并执行一次；不会自动重试")
    parser.add_argument("--status", action="store_true", help="仅查询缓存状态，不采样CD、不接管GPIO")
    args = parser.parse_args()
    if not args.run:
        print("未连接设备。添加--run执行；--run --status仅查询缓存状态。")
        print("当前PCB参考接线：CLK=1 CMD=8 D0=13 D1=2 D2=9 D3=12 CD=5；勿混用旧PCB屏幕默认接线。")
        return 0
    try:
        with Robot(port=args.port, timeout=15.0, read_only=args.status) as robot:
            if robot.get_info().get("capabilities", {}).get("sd_probe") is not True:
                raise RuntimeError("当前教学固件未提供sd_probe能力")
            if args.status:
                report = robot.sd.status()
                print(json.dumps({"cached_status": report}, ensure_ascii=False, indent=2))
                return 0
            report = robot.sd.probe(clk=CLK, cmd=CMD, d0=D0, d1=D1, d2=D2, d3=D3,
                                    cd=CD, frequency_khz=FREQUENCY_KHZ)
            passed = report["read_ok"] and report["cleanup_ok"]
            print(json.dumps({"passed": passed, "report": report}, ensure_ascii=False, indent=2))
            return 0 if passed else 1
    except Exception as error:
        print(f"SD探测未完成：{type(error).__name__}: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
