"""All ORM models live here.

We import all of them in __init__.py so that Alembic's autogenerate
picks up every model when it inspects `Base.metadata`. Without this
explicit import, Alembic would only see models that have been imported
somewhere in the running code at migration-generation time.
"""

from app.models.audit import AuditLog
from app.models.budget import Budget
from app.models.goal import Goal, GoalContribution
from app.models.item import Item
from app.models.nudge_log import NudgeLog
from app.models.profile import UserProfile
from app.models.transaction import Transaction
from app.models.user import User

__all__ = [
    "AuditLog",
    "Budget",
    "Goal",
    "GoalContribution",
    "Item",
    "NudgeLog",
    "UserProfile",
    "Transaction",
    "User",
]
