"""仅本地评价合成记录；比较总体准确率与少数类表现。"""
from ai_robot import evaluation


def main():
    result = evaluation.evaluate_records(evaluation.imbalance_demo())
    print('合成不均衡样本：')
    print('accuracy=', result['accuracy'])
    print('macro_f1=', result['macro_f1'])
    print('per_class=', result['per_class'])
    records, curve, selected_k = evaluation.knn_demo()
    print('验证集选K：', selected_k, '；最终测试集：', evaluation.evaluate_records(records)['accuracy'])


if __name__ == '__main__':
    main()
