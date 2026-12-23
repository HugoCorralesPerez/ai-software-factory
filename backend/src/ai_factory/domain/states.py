"""Run and task lifecycles.

The run lifecycle is an explicit state machine: every change of phase goes through
:func:`assert_transition`, so an illegal jump (for example ``DEVELOPING`` straight to
``COMPLETED``) is a programming error that fails loudly instead of a silent lie in the database.
"""

from enum import StrEnum

from ai_factory.domain.errors import InvalidTransitionError


class RunState(StrEnum):
    """Phase of the engineering process a run is in."""

    CREATED = "created"
    ANALYZING = "analyzing"
    REQUIREMENTS_READY = "requirements_ready"
    DESIGNING = "designing"
    ARCHITECTURE_READY = "architecture_ready"
    PLANNING = "planning"
    DEVELOPING = "developing"
    TESTING = "testing"
    FIXING = "fixing"
    AUDITING = "auditing"
    DOCUMENTING = "documenting"
    RELEASING = "releasing"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"

    @property
    def is_terminal(self) -> bool:
        return self in TERMINAL_STATES

    def follows(self, other: "RunState") -> bool:
        """Whether this phase comes later than ``other`` in the process."""
        order = list(RunState)
        return order.index(self) > order.index(other)


class RunActivity(StrEnum):
    """Whether anybody is working on the run right now.

    ``state`` says *where* in the process a run is; ``activity`` says *whether it is moving*.
    Keeping them apart is what lets a restart leave a run as "developing, interrupted" instead of
    inventing extra phases.
    """

    IDLE = "idle"
    QUEUED = "queued"
    RUNNING = "running"
    WAITING_APPROVAL = "waiting_approval"
    INTERRUPTED = "interrupted"
    FINISHED = "finished"


class TaskStatus(StrEnum):
    """Status of a unit of work.

    ``UNVERIFIED`` is deliberate: an agent finished producing the work, but nothing independent has
    confirmed it yet. Only a real check moves a task from there to ``COMPLETED``.
    """

    PENDING = "pending"
    RUNNING = "running"
    UNVERIFIED = "unverified"
    COMPLETED = "completed"
    FAILED = "failed"
    BLOCKED = "blocked"
    CANCELLED = "cancelled"

    @property
    def is_settled(self) -> bool:
        return self not in {TaskStatus.PENDING, TaskStatus.RUNNING}

    @property
    def satisfies_dependents(self) -> bool:
        """Whether tasks that depend on this one may start."""
        return self in {TaskStatus.UNVERIFIED, TaskStatus.COMPLETED}


TERMINAL_STATES: frozenset[RunState] = frozenset(
    {RunState.COMPLETED, RunState.FAILED, RunState.CANCELLED}
)

_FORWARD: dict[RunState, frozenset[RunState]] = {
    RunState.CREATED: frozenset({RunState.ANALYZING}),
    RunState.ANALYZING: frozenset({RunState.REQUIREMENTS_READY}),
    # The two "ready" states are where an optional human review happens. Rejecting sends the run
    # back to the phase that produced the document.
    RunState.REQUIREMENTS_READY: frozenset({RunState.DESIGNING, RunState.ANALYZING}),
    RunState.DESIGNING: frozenset({RunState.ARCHITECTURE_READY}),
    RunState.ARCHITECTURE_READY: frozenset({RunState.PLANNING, RunState.DESIGNING}),
    RunState.PLANNING: frozenset({RunState.DEVELOPING}),
    RunState.DEVELOPING: frozenset({RunState.TESTING}),
    RunState.TESTING: frozenset({RunState.FIXING, RunState.AUDITING}),
    RunState.FIXING: frozenset({RunState.TESTING}),
    RunState.AUDITING: frozenset({RunState.FIXING, RunState.DOCUMENTING}),
    RunState.DOCUMENTING: frozenset({RunState.FIXING, RunState.RELEASING}),
    RunState.RELEASING: frozenset({RunState.COMPLETED}),
    RunState.COMPLETED: frozenset(),
    RunState.FAILED: frozenset(),
    RunState.CANCELLED: frozenset(),
}

ACTIVE_STATES: tuple[RunState, ...] = tuple(s for s in RunState if s not in TERMINAL_STATES)


def allowed_transitions(state: RunState) -> frozenset[RunState]:
    """States reachable from ``state`` in the normal course of a run."""
    if state in TERMINAL_STATES:
        return frozenset()
    return _FORWARD[state] | {RunState.FAILED, RunState.CANCELLED}


def assert_transition(current: RunState, target: RunState) -> None:
    if target not in allowed_transitions(current):
        raise InvalidTransitionError(current.value, target.value)


def assert_resumable(current: RunState, resume_state: RunState | None) -> RunState:
    """Validate a resume request and return the phase the run goes back to.

    Failed and cancelled runs remember the phase they stopped in. A completed run is final: running
    the same specification again creates a new run instead of rewriting history.
    """
    if current is RunState.COMPLETED:
        raise InvalidTransitionError(current.value, "resume")
    if current in TERMINAL_STATES:
        if resume_state is None or resume_state in TERMINAL_STATES:
            raise InvalidTransitionError(current.value, "resume")
        return resume_state
    return current
