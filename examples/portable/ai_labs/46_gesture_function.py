'''
Author: 陌
Date: 2026-12-10 15:38:35
LastEditors: 陌
LastEditTime: 2026-12-10 15:57:46
'''
"""直接运行弹出识别预览并按手势更新7P屏幕/RGB；Q/Esc退出，无需SD。"""
from ai_robot import Robot, Vision

PORT = 'COM4'  # 按本板串口修改。


def main():
    with Vision() as ai, Robot(port=PORT) as robot:
        robot.display.set(panel='st7789_240x320', SCL=4, SDA=5, CS=15,
                          DC=7, RES=6, rotation=3)
        robot.start()
        for _ in range(500):
            result = ai.gesture()  # 单次调用内检查连续3帧；不弹窗口、不自动控制板。
            try:
                if not ai.preview(result, title='手势识别：Q/Esc退出'):
                    break
                robot.display.fill('black')
                if result['label'] == 'Thumb_Up':
                    robot.display.text('点赞！', x=8, y=8)
                    robot.led.color('green')
                elif result['label'] == 'Open_Palm':
                    robot.display.text('你好！', x=8, y=8)
                    robot.led.color('blue')
                else:
                    robot.display.text(result['name'] or '未识别到稳定手势', x=8, y=8)
                    robot.led.color('off')
                print(result['label'], result['score'], result['reason'])
            finally:
                result['image'].close()
            if not ai.preview_wait(.2):
                break


if __name__ == '__main__':
    main()
