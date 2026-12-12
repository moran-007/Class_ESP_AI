"""--run会按本地文本类别设置真实RGB；不会按输入文字直接移动舵机。"""
import argparse
import json
from ai_robot import Robot, ActionExecutor
from ai_robot.learning.text import LocalModel, rule

PORT='COM5'
# 这是本示例新定义的“任务类别提示灯”，不是执行输入文字的指令。
COLORS={'light':'yellow','motion':'blue','question':'green','chat':'white','unknown':'off'}


def run(options, *, robot_factory=Robot):
    model=LocalModel.load(options.model) if options.model else LocalModel()
    predicted,weights,_=model.predict(options.text)
    rule_label,_=rule(options.text)
    report={'text':options.text,'rule':rule_label,'model':predicted,
            'model_weights':weights,'execution':None,'physical_verified':False}
    if options.run:
        with robot_factory(port=options.port) as robot:
            robot.start()
            executor=ActionExecutor(robot)
            ticket=executor.prepare({'actions':[{'action':'light','color':COLORS[predicted]}]})
            report['execution']=executor.execute(ticket,confirmed=True).to_dict()
    print(json.dumps(report,ensure_ascii=False,indent=2)); return report


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--run',action='store_true'); p.add_argument('--port',default=PORT)
    p.add_argument('--text',default='请把灯打开'); p.add_argument('--model')
    run(p.parse_args())


if __name__=='__main__': main()
