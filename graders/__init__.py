from .grader_easy import EasyGrader
from .grader_medium import MediumGrader
from .grader_hard import HardGrader

GRADERS = {
    "task_easy": EasyGrader(),
    "task_medium": MediumGrader(),
    "task_hard": HardGrader(),
}
