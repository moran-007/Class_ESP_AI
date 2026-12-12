"""Local teaching algorithms; optional audio dependencies load on demand.

Use ``from ai_robot.learning import knn, text`` for the standard-library
modules. Import ``sound`` only for audio feature extraction/classification.
Importing this package never opens files, devices, windows or the network.
"""

__all__ = ["knn", "text", "sound"]
