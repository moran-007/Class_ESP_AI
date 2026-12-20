"""保存在 ESP32 上运行的语音助手配置，或只读查询当前状态。"""

from getpass import getpass

from ai_robot import Robot

PORT = "COM4"
SAVE_CONFIG = False  # 首次配置或更换服务器时改为 True。
VOICE = dict(
    enabled=True,
    url="https://ai.example.org",  # 填语音网关地址。
    protocol="voice_gateway_v1",
    device_id=None,                 # 原项目网关填登记的设备 ID。
    username=None,                  # 自建服务需要时填写。
    button_pin=0,                   # GPIO0 是板载 BOOT。
    record_seconds=4,
)


def main():
    if SAVE_CONFIG:
        key = getpass("API 密钥：")
        with Robot(port=PORT) as robot:
            robot.ai.configure_standalone(**VOICE, api_key=key)

    # 控制会话关闭后，再以只读方式查询板端状态。
    with Robot(port=PORT, read_only=True) as robot:
        status = robot.ai.standalone_status()
    print(status["state"], status["error"])


if __name__ == "__main__":
    main()
