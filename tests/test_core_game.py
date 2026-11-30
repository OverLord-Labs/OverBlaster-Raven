"""The rules of the game core: a port of the web game's tests/core.test.ts."""

import math

from overblaster.core import (
    CHIP_CAPACITY, CHIP_HOLD, COUNT_AT, GAME_AT, INTRO_END, LEVELS, MAX_LEVEL, WING_HOLD, Game, Head, InputFrame, Press, Rng, Turn, azd,
    empty_input, level_plan, level_say, ring_spots, simulate_level, Look,
)
from overblaster.core.types_ import Crystal, Gauge

DT = 1 / 30


def play(seed: int = 1) -> Game:
    g = Game(seed=seed)
    g.begin_game()
    g.drain()
    return g


def step(g: Game, secs: float, **kw):
    """Advance by secs seconds, one frame at a time. Keyword args fill the InputFrame. Returns the events."""
    out = []
    for _ in range(round(secs / DT)):
        f = empty_input()
        for k, v in kw.items():
            setattr(f, k, v)
        g.update(DT, f)
        out.extend(g.drain())
    return out


def look(g: Game, p) -> None:
    """Put the crosshair on a point of the sky by turning the head there."""
    g.view.az = p.az
    g.view.el = p.el


def types(events, t):
    return [e for e in events if e["type"] == t]


def test_rng_is_reproducible_from_a_seed():
    a, b = Rng(42), Rng(42)
    assert [a.next(), a.next(), a.next()] == [b.next(), b.next(), b.next()]


def test_rng_stays_in_range():
    r = Rng(3)
    for _ in range(1000):
        v = r.next()
        assert 0 <= v < 1


def test_azd_takes_the_short_way_round():
    assert azd(350, 10) == -20
    assert azd(10, 350) == 20


def test_every_level_has_a_name_and_a_plan():
    assert MAX_LEVEL == len(LEVELS)
    for n in range(4, MAX_LEVEL + 1):
        plan = level_plan(n, Rng(n))
        assert len(plan) > 0
        assert all(r.hp >= 1 and r.appr > 0 for r in plan)


def test_same_seed_same_plan():
    assert level_plan(20, Rng(5)) == level_plan(20, Rng(5))


def test_levels_say_numbers_above_19_as_tens_then_units():
    assert level_say(3) == ["level_word", "num_03", "name_2"]
    assert level_say(28) == ["level_word", "num_20", "num_08"]
    assert level_say(30) == ["level_word", "num_30"]


def test_a_shot_costs_one_unit_and_the_cooldown_limits_the_rate():
    g = play()
    c0 = g.run.charge
    step(g, 1.05, fire=True)
    assert 9 <= c0 - g.run.charge <= 11


def test_a_rock_that_reaches_you_ends_the_run_by_hull():
    g = play()
    g.run.t = 5
    w = g.run.worlds[0]
    w.spawn_at = 0
    w.p = 0.99
    w.speed = 1
    ev = step(g, 3)
    assert g.run.lost_cause == "hull"
    assert types(ev, "gameOver")
    assert g.phase == "over"


def test_out_of_battery_with_rocks_left_is_a_battery_loss():
    g = play()
    g.run.charge = 0
    g.run.crystals = []
    step(g, 3)
    assert g.run.lost_cause == "battery"


def test_destroying_a_rock_drops_crystals_and_aim_on_one_recharges_the_battery():
    g = play(7)
    g1 = g.run
    step(g, 1.2)  # the first rock spawns
    for _ in range(900):
        if g1.crystals:
            break
        live = g.live_rocks()
        if live:
            look(g, live[0])
        step(g, DT, fire=True)
    assert len(g1.crystals) > 0
    g1.charge = 50
    c = g1.crystals[0]
    look(g, c)
    step(g, 1.5)  # after the short delay
    assert g1.charge > 50


def test_the_chip_doubles_capacity_and_refills_when_held_2_4_s():
    g = play()
    r = g.run
    r.level = 3
    g.eject_chip(100, 0)
    look(g, r.chip)
    step(g, CHIP_HOLD + 0.3)
    assert r.chip_collected is True
    assert r.capacity == CHIP_CAPACITY
    assert r.charge == CHIP_CAPACITY


def test_level_14_will_not_end_until_its_wing_is_collected():
    g = play()
    g.run.chip_collected = True
    g.start_level(14)
    g.run.worlds = []
    step(g, 6)
    assert g.run.wing is not None
    assert g.run.mode == "playing"
    step(g, 5)
    assert g.run.mode == "playing"  # nothing to shoot, still waiting on the wing
    look(g, g.run.wing)
    step(g, WING_HOLD + 0.3)
    assert g.run.wings == 1
    assert g.run.mode == "intermission"


def test_level_28_can_be_reached_directly_and_still_ends_once_its_wing_is_taken():
    r = simulate_level(28, seed=1, noise=1, max_seconds=120)
    assert r.wings == 1
    assert r.seconds < 120


def test_aim_that_slips_drains_the_hold_instead_of_resetting_it():
    g = play()
    g.start_level(14)
    g.run.worlds = []
    step(g, 6)
    w = g.run.wing
    look(g, w)
    step(g, 1.0)
    d1 = w.dwell
    g.view.az = (w.az + 40) % 360
    step(g, 0.5)
    assert 0 < w.dwell < d1


def test_the_intro_runs_story_countdown_and_jump_then_hands_over_to_level_1_and_play():
    g = Game(seed=2)
    g.launch()
    assert types(g.drain(), "launch")
    g.begin_intro()
    ev = step(g, INTRO_END + 0.5)
    assert g.phase == "play"
    assert len(types(ev, "say")) >= 11  # 7 story lines + 3, 2, 1, go... and the level voice
    assert any(e["on"] for e in types(ev, "alarm"))
    assert any(e["name"] == "game" for e in types(ev, "music"))
    assert g.run.level == 1


def test_skip_story_lands_on_the_countdown_cuts_the_voice_and_keeps_the_later_cues():
    g = Game(seed=2)
    g.begin_intro()
    step(g, 3)
    f = empty_input()
    f.commands = ["skipStory"]
    g.update(DT, f)
    ev = g.drain()
    assert any(e["keys"] == [] for e in types(ev, "say"))
    assert COUNT_AT <= g.intro.t < COUNT_AT + 0.2  # the 3 is next, not the map
    rest = step(g, 6)
    assert any(e["keys"][:1] == ["m_three"] for e in types(ev + rest, "say"))  # voiced straight away
    assert any(e["keys"][:1] == ["m_go"] for e in types(rest, "say"))


def test_skip_intro_goes_straight_to_the_game():
    g = Game(seed=2)
    g.begin_intro()
    step(g, 2)
    f = empty_input()
    f.commands = ["skipIntro"]
    g.update(DT, f)
    assert g.intro.t >= GAME_AT


def test_absolute_head_orientation_sets_the_view_directly_and_ignores_keys_and_drag():
    g = play()
    step(g, 0.5, head=Head(350, 5), turn=Turn(1, 1), look=Look(50, 50))
    assert math.isclose(g.view.az, 350, abs_tol=1e-9)
    assert math.isclose(g.view.el, 5, abs_tol=1e-9)
    assert g.view.sensor_live is False
    step(g, DT, head=Head(-10, 99))
    assert math.isclose(g.view.az, 350, abs_tol=1e-9)
    assert g.view.el == 38


def test_two_games_with_one_seed_and_one_input_script_end_the_same():
    def run():
        g = play(9)
        step(g, 6, fire=True, turn=Turn(1, 0))
        return [g.run.charge, g.run.score, g.view.az, len(g.run.worlds)]

    assert run() == run()


def test_the_bot_clears_the_early_levels():
    for level in [1, 2, 4, 5, 6]:
        r = simulate_level(level, seed=1, noise=1)
        assert not r.lost, f"level {level}: {r.cause}"


def test_the_bot_collects_the_wing_on_level_14():
    r = simulate_level(14, seed=1, noise=1)
    assert not r.lost
    assert r.wings == 1


def test_a_press_on_the_title_launches_and_the_retry_button_restarts():
    g = Game(seed=1)
    f = empty_input()
    f.presses = [Press(320, 520)]
    g.update(DT, f)
    assert types(g.drain(), "launch")
    assert g.launching
    g.begin_game()
    g.drain()
    g.run.charge = 0
    g.run.crystals = []
    step(g, 3)
    assert g.phase == "over"
    f = empty_input()
    f.presses = [Press(320, 332)]  # inside RETRY LEVEL
    g.update(DT, f)
    assert g.phase == "play"
    assert g.run.level == 1 and g.run.score == 0


def _lose(g: Game) -> None:
    g.run.t = 5
    g.run.worlds[0].spawn_at = 0
    g.run.worlds[0].p = 0.99
    g.run.worlds[0].speed = 1
    step(g, 3)


def _gaps(azs):
    a = sorted(azs)
    return max((a[i + 1] - v if i + 1 < len(a) else a[0] + 360 - v) for i, v in enumerate(a))


def test_ring_spots_neighbours_are_far_apart_and_a_dozen_cover_the_circle():
    nxt = ring_spots(Rng(3))
    s = [nxt() for _ in range(12)]
    assert all(abs(azd(s[i], s[i - 1])) > 90 for i in range(1, len(s)))
    assert _gaps([(v + 360) % 360 for v in s]) < 90


def test_levels_1_to_3_and_the_bms_level_put_rocks_all_the_way_round():
    for n in (1, 2, 3, 12):
        g = play(n)
        g.start_level(n)
        assert _gaps([w.az for w in g.run.worlds]) < 140


def test_a_level_from_4_on_has_lumps_that_cover_most_of_the_circle():
    assert _gaps([(r.az + 360) % 360 for r in level_plan(10, Rng(2))]) < 120


def test_rock_speed_uses_the_approach_scale():
    from overblaster.core import APPROACH_SCALE

    w = play().make_world(0, 0, 0, 10, 3)
    assert math.isclose(w.speed, 1 / (10 * APPROACH_SCALE))


def test_retry_level_restores_the_score_and_wings_from_when_the_level_began_with_at_least_half_a_battery():
    g = play()
    g.run.score = 700
    g.run.wings = 1
    g.start_level(3)
    g.run.score = 900
    g.run.charge = 30
    _lose(g)
    assert g.phase == "over"
    g.retry_level()
    assert g.phase == "play" and g.run.level == 3 and g.run.mode == "playing" and g.run.lost_cause is None
    assert g.run.score == 700 and g.run.wings == 1 and g.run.charge >= g.run.capacity * 0.5
    assert len(g.run.worlds) > 0


def test_start_over_goes_back_to_level_1_with_no_score():
    g = play()
    g.start_level(3)
    g.run.score = 900
    _lose(g)
    g.start_over()
    assert g.phase == "play" and g.run.level == 1 and g.run.score == 0


def test_the_over_buttons_do_each_and_enter_retries_the_level():
    def lost(level):
        g = play()
        g.start_level(level)
        _lose(g)
        return g

    def press(g, y):
        f = empty_input()
        f.presses = [Press(320, y)]
        g.update(DT, f)

    g = lost(2)
    press(g, 332)  # RETRY LEVEL
    assert g.phase == "play" and g.run.level == 2
    g = lost(2)
    press(g, 410)  # START OVER
    assert g.phase == "play" and g.run.level == 1
    g = lost(2)
    press(g, 486)  # TITLE
    assert g.phase == "title"
    g = lost(2)
    f = empty_input()
    f.commands = ["launch"]  # Enter
    g.update(DT, f)
    assert g.phase == "play" and g.run.level == 2


def test_after_a_win_enter_starts_over_and_there_is_nothing_to_retry():
    g = play()
    g.start_level(3)
    g.run.score = 50
    _lose(g)
    g.run.lost_cause = "win"
    g.retry_level()
    assert g.phase == "over"
    f = empty_input()
    f.commands = ["launch"]
    g.update(DT, f)
    assert g.phase == "play" and g.run.level == 1 and g.run.score == 0


def _held_rock(g: Game):
    """A rock that never arrives, so the level stays on."""
    return g.make_world(0, 0, 9999, 30, 3)


def test_a_crystal_your_aim_gets_near_flies_to_the_crosshair_and_is_collected_even_if_you_look_away():
    g = play()
    R = g.run
    R.worlds = []
    R.tutorial = False
    R.charge = 50
    R.crystals = [Crystal(g.view.az + 4, g.view.el, 1.0, 0.0)]
    step(g, 0.05)
    assert R.crystals[0].locked
    step(g, 0.2, turn=Turn(1, 0))  # look away as it comes
    step(g, 1.0)
    assert not R.crystals and R.charge > 50


def test_a_fresh_crystal_sits_there_for_a_moment_even_right_under_the_crosshair():
    g = play()
    R = g.run
    R.worlds = [_held_rock(g)]
    R.tutorial = False
    R.crystals = [Crystal(g.view.az, g.view.el + 0.5, 0.0, 0.0)]
    step(g, 0.3)
    assert len(R.crystals) == 1 and not R.crystals[0].locked
    step(g, 1.0)
    assert not R.crystals


def test_a_crystal_out_of_reach_is_not_pulled():
    g = play()
    R = g.run
    R.worlds = [_held_rock(g)]
    R.crystals = [Crystal(g.view.az + 20, g.view.el, 1.0, 0.0)]
    step(g, 0.5)
    assert not R.crystals[0].locked


def test_bad_gauges_keep_apart_instead_of_stacking():
    g = play()
    R = g.run
    R.worlds = [_held_rock(g)]
    R.gauges = [Gauge(g.view.az + 0.2, 0, "red", 3, 0, 0, 0, 1, False, False, 2), Gauge(g.view.az + 0.3, 0, "red", 3, 0, 0, 0, 2, False, False, 2)]
    step(g, 1.0)
    a, b = R.gauges
    assert len(R.gauges) == 2 and math.hypot(azd(a.az, b.az), a.el - b.el) > 6


def test_a_bad_gauge_homes_in_fills_and_is_taken():
    g = play()
    R = g.run
    R.worlds = [_held_rock(g)]
    R.gauges = [Gauge(g.view.az + 8, 3, "red", 2, 0, 0, 0, 1, False, False, 2)]
    step(g, 1.2)
    assert R.gauges[0].on and R.gauges[0].dwell > 0.3
    step(g, 1.5)
    assert not R.gauges and R.bad is not None


def test_aim_assist_hits_a_rock_a_few_degrees_off_and_misses_one_well_away():
    g = play()
    R = g.run
    R.tutorial = False
    w = g.make_world(g.view.az + 3.2, 0, -1, 1e6, 5, p=0.05)
    w.azv = w.elv = 0
    R.worlds = [w]
    step(g, 0.3, fire=True)
    assert w.hp < 5
    v = g.make_world(g.view.az + 9, 0, -1, 1e6, 5, p=0.05)
    v.azv = v.elv = 0
    R.worlds = [v]
    step(g, 0.3, fire=True)
    assert v.hp == 5
