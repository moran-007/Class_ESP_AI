"""直接运行会弹出识别预览、打开摄像头并更新屏幕/RGB；Q/Esc退出，无需SD。"""
from ai_robot import Robot, Vision

PORT = 'COM4'  # 按本板串口修改。


def main():
    with Vision() as ai, Robot(port=PORT) as robot:
        # 当前7P ST7789接线；保留本机已选的rotation=3。
        robot.display.set(panel='st7789_240x320', SCL=4, SDA=5, CS=15,
                          DC=7, RES=6, rotation=3)
        robot.start()
        for _ in range(30):  # 循环复用模型；Ctrl+C也会释放本次会话。
            result = ai.image()  # 也可写ai.image('我的图片.jpg')，无需摄像头。
            try:
                if not ai.preview(result, title='图像识别：Q/Esc退出'):
                    break
                print(result['label'], result['score'], result['reason'])
                robot.display.image(result['image'])
                if result['label'] == 'banana':
                    robot.display.text('识别到香蕉', x=8, y=8)
                    robot.led.color('yellow')
                elif result['accepted']:
                    robot.display.text(result['name'][:40], x=8, y=8)
                    robot.led.color('blue')
                else:
                    robot.display.text('未确定，请换角度', x=8, y=8)
                    robot.led.color('off')
            finally:
                result['image'].close()
            if not ai.preview_wait(.5):
                break


if __name__ == '__main__':
    main()
