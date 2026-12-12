"""--run会启用I2S、录2秒并驱动RGB；默认使用合成音检查流程，不联网。"""
import argparse
import json
from ai_robot import Robot, ActionExecutor, ClassificationResult

PORT = 'COM5'
AUDIO = dict(bclk=42,ws=41,din=21,dout=40,sd=39,mic_channel='left',volume=20)
COLORS = {'clap':'blue','knock':'green','noise':'yellow'}


def run(options, *, robot_factory=Robot):
    from ai_robot.learning import sound
    import numpy as np
    if options.model:
        model=sound.KNN.load(options.model)
    else:
        rng=np.random.default_rng(42)
        labels=[label for label in sound.LABELS for _ in range(20)]
        model=sound.KNN([sound.extract(sound.synth(label,rng)) for label in labels],labels)
    def predict(samples):
        label,votes,_=model.predict(sound.extract(samples))
        return ClassificationResult(label,votes[label]/sum(votes.values()),'vote_fraction',
            source='esp32_microphone' if options.run else 'synthetic_demo',
            model_id=options.model or 'synthetic-demo')
    if options.run:
        with robot_factory(port=options.port,timeout=5) as robot:
            robot.audio.set(**AUDIO); robot.start()
            clip=robot.audio.record(2)
            result=predict(sound.from_audio_clip(clip))
            executor=ActionExecutor(robot)
            ticket=executor.prepare({'actions':[{'action':'light','color':COLORS[result.label]}]})
            execution=executor.execute(ticket,confirmed=True).to_dict()
    else:
        result=predict(sound.synth('clap',np.random.default_rng(9)))
        execution=None
    report={'prediction':result.to_dict(),'execution':execution,
            'model_source':'personal' if options.model else 'synthetic demonstration; not microphone accuracy',
            'physical_verified':False}
    print(json.dumps(report,ensure_ascii=False,indent=2)); return report


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--run',action='store_true'); p.add_argument('--port',default=PORT)
    p.add_argument('--model',help='建议使用本人真实录音训练的JSON模型')
    run(p.parse_args())


if __name__=='__main__': main()
