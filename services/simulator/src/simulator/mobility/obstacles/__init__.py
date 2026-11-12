"""Obstacle detection and exclusion mask generation."""

from simulator.mobility.obstacles.exclusion_mask import create_obstacle_mask
from simulator.mobility.obstacles.obstacle_detector import ObstacleDetector

__all__ = [
    "ObstacleDetector",
    "create_obstacle_mask",
]
