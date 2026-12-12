"""默认仅导入合成静态证据；--run 并人工确认后会改变真实RGB。"""
import argparse
import json
from pathlib import Path
import tempfile
from ai_robot import Robot, ActionExecutor, HardwareBindings, hardware_learning
from ai_robot.learning import vision

PORT = 'COM5'  # 使用本板串口；不自动寻找开发板。


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', action='store_true')
    parser.add_argument('--port', default=PORT)
    options = parser.parse_args()
    frame = vision.demo_frame()
    detector, settings = vision.ColorDetector(), vision.Settings()
    detections = detector.detect(frame, settings)
    report = vision.report(frame, detections, 'synthetic-demo', detector.name, settings, 0, 'demo-1')
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / 'evidence.json'
        vision.save_report(path, report)
        evidence = hardware_learning.import_evidence(path)
    assert evidence['static'] and evidence['captured_at'] is None
    selected = next(item for item in evidence['suggestions'] if item['accepted'])
    print('静态合成来源，未验证为真实画面：', selected['declared_source'])
    print(json.dumps(selected['plan'], ensure_ascii=False, indent=2))
    if not options.run:
        print('未连接硬件。显式 --run --port COMx 并确认后才执行。')
        return
    with Robot(port=options.port) as robot:
        robot.start()
        executor = ActionExecutor(robot, bindings=HardwareBindings(brightness=8), allowed_tools=('light',))
        ticket = executor.prepare(selected['plan'])
        print(ticket.to_dict())
        if input('已核对来源与本板，执行这一次灯光？输入 YES：') != 'YES':
            executor.invalidate()
            return
        print(executor.execute(ticket, confirmed=True).to_dict())
        robot.wait(1)


if __name__ == '__main__':
    main()
