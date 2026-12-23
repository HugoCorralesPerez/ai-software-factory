from itertools import pairwise

import pytest

from ai_factory.domain.errors import InvalidTransitionError
from ai_factory.domain.states import (
    ACTIVE_STATES,
    TERMINAL_STATES,
    RunState,
    TaskStatus,
    allowed_transitions,
    assert_resumable,
    assert_transition,
)


def test_happy_path_is_connected() -> None:
    path = [
        RunState.CREATED,
        RunState.ANALYZING,
        RunState.REQUIREMENTS_READY,
        RunState.DESIGNING,
        RunState.ARCHITECTURE_READY,
        RunState.PLANNING,
        RunState.DEVELOPING,
        RunState.TESTING,
        RunState.FIXING,
        RunState.TESTING,
        RunState.AUDITING,
        RunState.DOCUMENTING,
        RunState.RELEASING,
        RunState.COMPLETED,
    ]
    for current, target in pairwise(path):
        assert_transition(current, target)


def test_a_run_cannot_be_completed_without_going_through_release() -> None:
    for state in ACTIVE_STATES:
        if state is not RunState.RELEASING:
            assert RunState.COMPLETED not in allowed_transitions(state)
    with pytest.raises(InvalidTransitionError):
        assert_transition(RunState.DEVELOPING, RunState.COMPLETED)


@pytest.mark.parametrize("state", ACTIVE_STATES)
def test_every_active_state_can_fail_or_be_cancelled(state: RunState) -> None:
    assert {RunState.FAILED, RunState.CANCELLED} <= allowed_transitions(state)


@pytest.mark.parametrize("state", sorted(TERMINAL_STATES))
def test_terminal_states_are_final(state: RunState) -> None:
    assert allowed_transitions(state) == frozenset()


def test_resuming_returns_to_the_phase_that_stopped() -> None:
    assert assert_resumable(RunState.FAILED, RunState.TESTING) is RunState.TESTING
    assert assert_resumable(RunState.DEVELOPING, None) is RunState.DEVELOPING
    with pytest.raises(InvalidTransitionError):
        assert_resumable(RunState.COMPLETED, RunState.TESTING)
    with pytest.raises(InvalidTransitionError):
        assert_resumable(RunState.FAILED, None)


def test_unverified_work_unblocks_dependents_but_is_not_completed() -> None:
    assert TaskStatus.UNVERIFIED.satisfies_dependents
    assert not TaskStatus.FAILED.satisfies_dependents
    assert TaskStatus.UNVERIFIED is not TaskStatus.COMPLETED
