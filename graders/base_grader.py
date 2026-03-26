from __future__ import annotations
from abc import ABC, abstractmethod
from typing import Dict, Any, List
from env.models import Action, GraderResult


class BaseGrader(ABC):
    """
    Abstract base class for task graders.
    
    Each grader deterministically scores an episode's action history
    against the ground truth for that task.
    """
    
    task_id: str = ""

    @abstractmethod
    def grade(self, action_history: List[Action], final_reward: float) -> GraderResult:
        """
        Score a completed episode.
        
        Args:
            action_history: All actions the agent took during the episode.
            final_reward: Cumulative reward from the environment.
        
        Returns:
            GraderResult with score in [0.0, 1.0].
        """
        ...

    def _normalize_to_unit(self, raw: float, max_raw: float) -> float:
        """Clamp and normalize raw score to [0.0, 1.0]."""
        return round(max(0.0, min(1.0, raw / max_raw)), 4)
