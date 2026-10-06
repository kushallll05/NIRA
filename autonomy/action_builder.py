from autonomy.planning import PlanStep
from tools.action import Action


class ActionBuilder:
    """
    Converts planned steps into executable actions.

    The initial implementation uses explicit mappings.
    Later, Nira's cognitive layer can produce structured
    tool calls directly.
    """

    def build(
        self,
        step: PlanStep,
    ) -> Action:
        """
        Build an executable action from a plan step.
        """

        description = step.description.strip()

        if not description:
            raise ValueError(
                "Cannot build an action from an empty plan step."
            )

        action = Action(
            tool_name="unresolved",
            description=description,
        )

        step.attach_action(action)

        return action