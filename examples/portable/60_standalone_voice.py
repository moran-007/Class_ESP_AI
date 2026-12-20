"""通过 USB 查询或配置 ESP32 语音助手。启用后，按下板上按键会录音并上传到配置的网关。"""

import argparse
from getpass import GetPassWarning, getpass
import json
import os
import warnings

from ai_robot import Robot, RobotError


def read_secret(label, *environment_keys):
    for name in environment_keys:
        value = os.getenv(name)
        if value:
            return value
    with warnings.catch_warnings():
        warnings.simplefilter("error", GetPassWarning)
        return getpass(label)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", default="AUTO", help="ESP32 的 USB 串口，默认自动识别")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--enable", action="store_true", help="保存板载语音助手配置")
    action.add_argument("--disable", action="store_true", help="停用助手并清除所保存的网关凭据")
    parser.add_argument("--url", default=os.getenv("AI_MAKER_VOICE_URL"), help="服务的 HTTPS 基址或 custom_json 端点")
    parser.add_argument("--protocol", choices=("voice_gateway_v1", "openai_compatible", "custom_json"),
                        default="voice_gateway_v1")
    parser.add_argument("--username", help="服务需要时填写用户名")
    parser.add_argument("--device-id", help="语音网关的注册设备 ID")
    parser.add_argument("--model", help="openai_compatible 聊天模型 ID")
    parser.add_argument("--speech-url", help="单独的 OpenAI 兼容语音服务 HTTPS 基址")
    parser.add_argument("--stt-model", default="whisper-1", help="语音识别模型")
    parser.add_argument("--tts-model", default="tts-1", help="语音合成模型")
    parser.add_argument("--tts-voice", default="alloy", help="语音合成音色")
    parser.add_argument("--auth-header", choices=("Authorization", "X-API-Key", "Api-Key"),
                        default="Authorization", help="custom_json 聊天鉴权头")
    parser.add_argument("--prompt-field", default="text", help="custom_json 请求的文字字段名")
    parser.add_argument("--reply-path", default="answer", help="custom_json 回复的点分 JSON 路径")
    parser.add_argument("--button-pin", type=int, default=2, help="按键接此 GPIO 和 GND，板载 BOOT 可选 0")
    parser.add_argument("--record-seconds", type=int, default=4, help="每轮录音秒数，范围 1～10")

    # BCLK、WS 由两块 I2S 模块共用，麦克风和功放的数据线各用一个 GPIO。
    parser.add_argument("--bclk", type=int, default=42, help="I2S BCLK/SCK GPIO")
    parser.add_argument("--ws", type=int, default=41, help="I2S WS/LRCLK GPIO")
    parser.add_argument("--din", type=int, default=21, help="麦克风 SD/DOUT 接此 GPIO")
    parser.add_argument("--dout", type=int, default=40, help="功放 DIN 接此 GPIO")
    parser.add_argument("--sd", type=int, default=39, help="功放 SD/EN GPIO，固定启用时用 -1")
    parser.add_argument("--mic-channel", choices=("left", "right"), default="left", help="麦克风 L/R 选择")
    parser.add_argument("--volume", type=int, default=20, help="播报音量，范围 0～100")
    args = parser.parse_args()

    api_key = speech_api_key = None
    device_id = args.device_id
    if args.enable:
        if not args.url:
            parser.error("--enable 需要 --url 或 AI_MAKER_VOICE_URL")
        if args.protocol == "openai_compatible" and not args.model:
            parser.error("openai_compatible 需要 --model")
        if args.protocol == "custom_json" and not args.speech_url:
            parser.error("custom_json 需要 --speech-url")
        if args.protocol == "voice_gateway_v1":
            if args.speech_url:
                parser.error("--speech-url 适用于 openai_compatible 或 custom_json")
            if device_id is None:
                device_id = os.getenv("AI_MAKER_DEVICE_ID")
        elif device_id:
            parser.error("--device-id 适用于 voice_gateway_v1")
        key_env = ("AI_MAKER_VOICE_API_KEY", "AI_MAKER_DEVICE_TOKEN") if args.protocol == "voice_gateway_v1" else (
            "AI_MAKER_VOICE_API_KEY",
        )
        api_key = read_secret("服务器 API 密钥或注册设备 Token：", *key_env)
        if args.speech_url:
            speech_api_key = read_secret("语音服务 API 密钥：", "AI_MAKER_SPEECH_API_KEY")

    # 默认不占用控制会话，查询时 ESP32 可以继续问答。
    with Robot(port=args.port, read_only=not (args.enable or args.disable), timeout=5) as robot:
        if args.enable:
            status = robot.ai.configure_standalone(
                enabled=True, url=args.url, protocol=args.protocol, api_key=api_key,
                username=args.username, device_id=device_id,
                button_pin=args.button_pin, record_seconds=args.record_seconds,
                bclk=args.bclk, ws=args.ws, din=args.din, dout=args.dout, sd=args.sd,
                mic_channel=args.mic_channel, volume=args.volume,
                model=args.model, speech_url=args.speech_url, speech_api_key=speech_api_key,
                stt_model=args.stt_model, tts_model=args.tts_model, tts_voice=args.tts_voice,
                auth_header=args.auth_header, prompt_field=args.prompt_field, reply_path=args.reply_path,
            )
        elif args.disable:
            status = robot.ai.configure_standalone(enabled=False)
        else:
            status = robot.ai.standalone_status()

    print(json.dumps(status, ensure_ascii=False, indent=2))
    if args.enable:
        print("配置已保存。设备使用板上已保存的 Wi-Fi 和屏幕接线，独立供电后按键提问。")


if __name__ == "__main__":
    try:
        main()
    except GetPassWarning:
        raise SystemExit("请在能隐藏输入的终端填写网关密钥。") from None
    except (RobotError, ValueError, OSError) as failure:
        raise SystemExit(str(failure)) from None
