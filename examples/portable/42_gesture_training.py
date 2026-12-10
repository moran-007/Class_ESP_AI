"""合成关键点分组训练与拒识；不打开摄像头或开发板。"""
from ai_robot.learning import gesture


def main():
    dataset = gesture.demo_dataset('hand')
    model, report = gesture.train(dataset)
    feature = gesture.vector('hand', gesture.demo_points('hand', '张开手掌'), 640, 480)
    result = gesture.Predictor(model).predict(feature)
    print('合成来源：', dataset.source, '；分组划分：', report['group_counts'])
    print(result)
    action = gesture.mapped_action(result['label'], {'张开手掌': '蓝灯'})
    print('仅候选动作，未执行：', action)


if __name__ == '__main__':
    main()
