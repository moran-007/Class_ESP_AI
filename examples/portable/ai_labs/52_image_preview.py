"""运行后打开电脑摄像头，显示图像分类结果。按 Q 或 Esc 退出。"""
from ai_robot import Vision

CAMERA = 0


def main():
    with Vision(camera=CAMERA) as vision:
        while True:
            result = vision.image()
            try:
                if not vision.preview(result, title='图像识别'):
                    break
            finally:
                result['image'].close()
            if not vision.preview_wait(0.25):
                break


if __name__ == '__main__':
    main()
