from dataclasses import dataclass
from datetime import datetime

from autonomy.goals import GoalManager


@dataclass
class InternalCycleResult:
    """
    Result produced by one internal cognition cycle.
    """

    observed: bool
    state_updated: bool
    work_available: bool
    action_needed: bool
    timestamp: datetime


class NiraInternalLoop:
    """
    Coordinates one cycle of Nira's continuous internal processing.
    """

    def __init__(
        self,
        goals: GoalManager,
    ) -> None:
        self.goals = goals
        self.cycle_count = 0

    def run_cycle(self) -> InternalCycleResult:
        """
        Execute one internal cognition cycle.
        """

        self.cycle_count += 1

        observed = self.observe()

        state_updated = self.update_internal_state()

        work_available = self.check_pending_work()

        action_needed = self.decide_action(
            work_available=work_available,
        )

        return InternalCycleResult(
            observed=observed,
            state_updated=state_updated,
            work_available=work_available,
            action_needed=action_needed,
            timestamp=datetime.now().astimezone(),
        )

    def observe(self) -> bool:
        """
        Observe information available to Nira.
        """

        return True

    def update_internal_state(self) -> bool:
        """
        Update Nira's internal state using observations.
        """

        return True

    def check_pending_work(self) -> bool:
        """
        Check whether Nira currently has pending work.
        """

        return self.goals.has_pending_work()

    def decide_action(
        self,
        work_available: bool,
    ) -> bool:
        """
        Decide whether Nira needs to perform an action.
        """

        return work_available