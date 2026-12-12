"""按Enter后打开电脑摄像头并保存标注图片；Ctrl+C停止，不操作开发板。"""
from pathlib import Path
from ai_robot import ImageTrainer

DATASET = Path.cwd() / 'AI_Maker_Training'
LABELS = ('香蕉', '苹果')  # 改成你准备训练的类别。
CAMERA = 0


def main():
    with ImageTrainer(DATASET, camera=CAMERA) as trainer:
        for label in LABELS:
            for batch in range(3):
                input(f'请放好“{label}”，变换位置、背景或角度，按Enter采集第{batch+1}/3批：')
                result = trainer.capture(label, count=6, interval=.2)
                print('保存', result['added'], '张；采集组', result['group'])
    print('样本保存在', DATASET)
    print('同一批图片共用group；真正独立场景需要本人变换后再采，不由软件保证。')


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print('\n已停止，已经保存的标注图片保留。')
