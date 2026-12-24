"""Local USB control for the AI Maker teaching firmware."""

from .client import Robot
from .errors import (
    ConnectionLostError,
    DeviceError,
    ProtocolError,
    RequestTimeout,
    RobotError,
    UnsupportedCapability,
)
from .transport import SerialTransport, Transport
from .pages import validate_project, load_project
from .audio import AudioClip, load_audio_url
from .program import Program
from .voice import VoiceClient, VoiceError, VoiceReply
from .actions import ActionExecutor, HardwareBindings, PreparedPlan, ExecutionReport
from .perception import ClassificationResult, Frame, Detection, PerceptionResult, VisionProvider
from .camera import CameraSettings, CameraShot
from .camera_feed import BoardCameraFeed
from .camera_snapshot import read_camera_frame
from .vision_gate import VisionGate
from .vision import Vision, recognize_image, recognize_gesture
from .board_vision import BoardVision
from .vision_models import prepare_vision_models, check_vision_models
from .learning.trainer import ImageTrainer
from .classroom import open_lab, open_labs, copy_examples

__all__ = [
    "Robot", "RobotError", "DeviceError", "ProtocolError", "RequestTimeout",
    "ConnectionLostError", "UnsupportedCapability", "SerialTransport", "Transport",
    "validate_project", "load_project", "AudioClip", "load_audio_url", "Program",
    "VoiceClient", "VoiceError", "VoiceReply",
    "ActionExecutor", "HardwareBindings", "PreparedPlan", "ExecutionReport",
    "ClassificationResult", "Frame", "Detection", "PerceptionResult", "VisionProvider", "CameraSettings", "CameraShot",
    "BoardCameraFeed", "BoardVision", "read_camera_frame", "VisionGate",
    "Vision", "recognize_image", "recognize_gesture", "prepare_vision_models", "check_vision_models",
    "ImageTrainer", "open_lab", "open_labs", "copy_examples",
]
__version__ = "0.18.0+distributed.2"
