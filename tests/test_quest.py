# tests/test_quest.py — DungeonClearQuest state machine and rewards.

import pytest

from player import Player
from quest import (
    DungeonClearQuest,
    STATE_INACTIVE,
    STATE_ACTIVE,
    STATE_COMPLETE,
    STATE_REWARDED,
)
from settings import DUNGEON_KILL_QUEST_TARGET


class FakePlayer:
    def __init__(self, hp=10, max_hp=100):
        self.hp = hp
        self.max_hp = max_hp
        self.xp_gained = 0

    def add_xp(self, amount):
        self.xp_gained += amount


def _complete(q):
    q.accept()
    for _ in range(q.kills_needed):
        q.on_enemy_killed()
    assert q.state == STATE_COMPLETE


def test_initial_state():
    q = DungeonClearQuest()
    assert q.state == STATE_INACTIVE
    assert q.kills_needed == DUNGEON_KILL_QUEST_TARGET
    assert q.kills_current == 0
    assert q.is_active is False
    assert q.is_complete is False
    assert q.is_rewarded is False
    assert q.description == ''


def test_accept_transitions_inactive_to_active():
    q = DungeonClearQuest()
    q.accept()
    assert q.state == STATE_ACTIVE
    assert q.is_active is True


def test_accept_is_noop_when_not_inactive():
    for setup_state in (STATE_ACTIVE, STATE_COMPLETE, STATE_REWARDED):
        q = DungeonClearQuest()
        q.state = setup_state
        q.accept()
        assert q.state == setup_state


def test_kills_accumulate_while_inactive_but_capped():
    q = DungeonClearQuest()
    for i in range(1, q.kills_needed + 1):
        q.on_enemy_killed()
        # Kills are never wasted before accepting.
        assert q.kills_current == i
        # ...but the quest only becomes COMPLETE from ACTIVE.
        assert q.state == STATE_INACTIVE

    # Extra pre-accept kills do not exceed the target.
    q.on_enemy_killed()
    assert q.kills_current == q.kills_needed
    assert q.state == STATE_INACTIVE


def test_accept_after_target_met_completes_immediately():
    """H2: pre-accept kills must not soft-lock the quest."""
    q = DungeonClearQuest()
    for _ in range(q.kills_needed):
        q.on_enemy_killed()
    assert q.state == STATE_INACTIVE

    q.accept()
    assert q.state == STATE_COMPLETE
    assert q.is_complete is True

    # Reward is still reachable.
    p = FakePlayer(hp=10, max_hp=100)
    q.collect_reward(p)
    assert q.state == STATE_REWARDED
    assert p.xp_gained == 150
    assert p.hp == 100


def test_accept_before_target_keeps_partial_progress():
    q = DungeonClearQuest()
    q.on_enemy_killed()
    q.on_enemy_killed()
    assert q.kills_current == 2

    q.accept()
    assert q.state == STATE_ACTIVE
    assert q.kills_current == 2

    # Remaining kills complete the quest.
    for _ in range(q.kills_needed - 2):
        q.on_enemy_killed()
    assert q.state == STATE_COMPLETE
    assert q.kills_current == q.kills_needed


def test_kills_ignored_when_complete_or_rewarded():
    for setup_state in (STATE_COMPLETE, STATE_REWARDED):
        q = DungeonClearQuest()
        q.state = setup_state
        q.kills_current = q.kills_needed
        q.on_enemy_killed()
        assert q.kills_current == q.kills_needed
        assert q.state == setup_state


def test_kills_accumulate_and_complete_at_target():
    q = DungeonClearQuest()
    q.accept()
    for i in range(1, q.kills_needed):
        q.on_enemy_killed()
        assert q.kills_current == i
        assert q.state == STATE_ACTIVE
    q.on_enemy_killed()
    assert q.kills_current == q.kills_needed
    assert q.state == STATE_COMPLETE
    assert q.is_complete is True

    # Further kills do not exceed the target.
    q.on_enemy_killed()
    assert q.kills_current == q.kills_needed
    assert q.state == STATE_COMPLETE


def test_description_texts():
    q = DungeonClearQuest()
    assert q.description == ''

    q.accept()
    assert q.description == f'Quest: Slay dungeon enemies  0/{q.kills_needed}'
    q.on_enemy_killed()
    assert q.description == f'Quest: Slay dungeon enemies  1/{q.kills_needed}'

    _complete(q)
    assert q.description == 'Quest: COMPLETE — return to the Elder!'

    q.collect_reward(FakePlayer())
    assert q.description == 'Quest: Completed'


def test_collect_reward_grants_xp_and_full_heal():
    q = DungeonClearQuest()
    _complete(q)
    p = FakePlayer(hp=10, max_hp=100)
    q.collect_reward(p)
    assert p.xp_gained == 150
    assert p.hp == 100
    assert q.state == STATE_REWARDED
    assert q.is_rewarded is True


def test_collect_reward_with_real_player():
    q = DungeonClearQuest()
    _complete(q)
    p = Player(0, 0)
    p.hp = 10
    q.collect_reward(p)
    # 150 XP from level 1: levels to 2 (threshold 100), 50 XP into next level.
    assert p.level == 2
    assert p.xp == 50
    assert p.hp == p.max_hp
    assert q.state == STATE_REWARDED


def test_collect_reward_noop_when_not_complete():
    for setup_state in (STATE_INACTIVE, STATE_ACTIVE, STATE_REWARDED):
        q = DungeonClearQuest()
        q.state = setup_state
        p = FakePlayer(hp=10, max_hp=100)
        q.collect_reward(p)
        assert q.state == setup_state
        assert p.xp_gained == 0
        assert p.hp == 10


def test_collect_reward_is_idempotent():
    q = DungeonClearQuest()
    _complete(q)
    p = FakePlayer(hp=10, max_hp=100)
    q.collect_reward(p)
    q.collect_reward(p)
    assert p.xp_gained == 150
    assert q.state == STATE_REWARDED


@pytest.mark.parametrize(
    "state, active, complete, rewarded",
    [
        (STATE_INACTIVE, False, False, False),
        (STATE_ACTIVE, True, False, False),
        (STATE_COMPLETE, False, True, False),
        (STATE_REWARDED, False, False, True),
    ],
)
def test_state_properties(state, active, complete, rewarded):
    q = DungeonClearQuest()
    q.state = state
    assert q.is_active is active
    assert q.is_complete is complete
    assert q.is_rewarded is rewarded
