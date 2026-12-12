"""--run会读取真实ADC并驱动板载RGB；默认仅演示分类，不连接设备。"""
import argparse
import json
from ai_robot import Robot, ActionExecutor, ClassificationResult
from ai_robot.learning.knn import KNN, demo_rows

PORT = 'COM5'
ADC_PIN = 1  # 电位器输出；供电与输入须在允许的3.3V域。
COLORS = {'low':'blue', 'medium':'green', 'high':'red'}


def run(options, *, robot_factory=Robot):
    model = KNN.load(options.model) if options.model else KNN().fit(demo_rows())
    reports = []
    def predict(value, robot=None):
        label, votes, _ = model.predict(value)
        result = ClassificationResult(label, votes[label]/sum(votes.values()),
            'vote_fraction', source='esp32_adc' if robot else 'demo',
            model_id=options.model or 'synthetic-demo')
        item = {'adc':value,'prediction':result.to_dict()}
        if robot:
            executor = ActionExecutor(robot)
            ticket = executor.prepare({'actions':[{'action':'light','color':COLORS[label]}]})
            item['execution'] = executor.execute(ticket,confirmed=True).to_dict()
            if not item['execution']['ok']: raise RuntimeError(item['execution']['error'])
        reports.append(item)
    if options.run:
        with robot_factory(port=options.port) as robot:
            robot.start()
            robot.analog.set(options.pin)
            for _ in range(options.samples):
                predict(robot.adc.read(options.pin),robot)
                robot.wait(0.1)
    else:
        for value in (350,2048,3800): predict(value)
    print(json.dumps(reports,ensure_ascii=False,indent=2))
    return reports


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--run',action='store_true'); p.add_argument('--port',default=PORT)
    p.add_argument('--pin',type=int,default=ADC_PIN); p.add_argument('--model')
    p.add_argument('--samples',type=int,default=5)
    a=p.parse_args()
    if not 1<=a.samples<=100: p.error('--samples须为1～100')
    run(a)


if __name__=='__main__': main()
