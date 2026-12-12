"""打开电脑摄像头和7P屏幕/RGB；使用自己训练的模型，Q/Esc退出，无需SD。"""
from pathlib import Path
from ai_robot import Robot, Vision

MODEL = Path.cwd() / 'AI_Maker_Training' / 'classroom_model.npz'
PORT = 'COM4'


def main():
    if not MODEL.is_file():
        raise FileNotFoundError('请先运行47采集、48训练，得到classroom_model.npz')
    with Vision(image_model=MODEL) as ai, Robot(port=PORT) as robot:
        robot.display.set(panel='st7789_240x320', SCL=4, SDA=5, CS=15,
                          DC=7, RES=6, rotation=3)
        robot.start()
        for _ in range(100):
            result = ai.image()  # 这里调用的就是你在48导出的课堂模型。
            try:
                if not ai.preview(result, title='自己的图像模型：Q/Esc退出'):
                    break
                robot.display.image(result['image'])
                if result['label'] == '香蕉':
                    robot.display.text('我的模型：香蕉', x=8, y=8)
                    robot.led.color('yellow')
                elif result['label'] == '苹果':
                    robot.display.text('我的模型：苹果', x=8, y=8)
                    robot.led.color('red')
                else:
                    robot.display.text('未确定，请换角度', x=8, y=8)
                    robot.led.color('off')
                print(result['label'], result['score'], result['reason'])
            finally:
                result['image'].close()
            if not ai.preview_wait(.2):
                break


if __name__ == '__main__':
    main()
