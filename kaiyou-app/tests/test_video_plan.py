"""A video as atoms: one frame per leased slice, asked first, resumed where it stopped."""
import pytest

from kaiyou import hexstore
from kaiyou import video_plan as VP


@pytest.fixture()
def store(tmp_path):
    return hexstore.HexStore(str(tmp_path / "k.hex"))


class _Room:
    ram_free_mb = 20000
    busy = False
    on_battery = False


def test_a_clip_is_a_plan_of_frames():
    plan = VP.plan_video("a beach", seconds=2, fps=12, width=256, height=256)
    assert len(plan.frames) == 24
    assert plan.frames[0].t == 0.0 and plan.frames[-1].index == 23
    assert plan.resume_from() == 0


def test_the_same_prompt_and_settings_have_the_same_fingerprint():
    a = VP.plan_video("a beach", seconds=2, fps=12, width=256, height=256)
    b = VP.plan_video("a beach", seconds=2, fps=12, width=256, height=256)
    c = VP.plan_video("a beach", seconds=2, fps=12, width=256, height=256, seed=7)
    assert a.fingerprint == b.fingerprint
    assert a.fingerprint != c.fingerprint


def test_each_frame_is_rendered_once_on_its_own_leased_slice(store):
    plan = VP.plan_video("a beach", seconds=1, fps=4, width=128, height=128)
    made = []
    result = VP.render(plan, lambda f: made.append(f.index) or True, store=store, sample=_Room())
    assert result["source"] == "computed" and len(made) == 4
    keys = [str(k) for k, _, _ in store.records_with_meta()]
    assert sum("hw:route:" in k and "held" in k for k in keys) == 4
    assert sum("hw:route:" in k and "released" in k for k in keys) == 4


def test_asking_for_the_same_clip_again_costs_no_render(store):
    plan = VP.plan_video("a beach", seconds=1, fps=4, width=128, height=128)
    made = []
    VP.render(plan, lambda f: made.append(f.index) or True, store=store, sample=_Room())
    again = VP.render(VP.plan_video("a beach", seconds=1, fps=4, width=128, height=128),
                      lambda f: made.append(f.index) or True, store=store, sample=_Room())
    assert again["source"] == "memo" and len(made) == 4


def test_a_clip_stopped_halfway_resumes_at_the_first_frame_left(store):
    plan = VP.plan_video("a beach", seconds=1, fps=4, width=128, height=128)

    def render_frame(frame):
        if frame.index >= 2:
            return False
        return True

    VP.render(plan, render_frame, store=store, sample=_Room())
    assert plan.resume_from() == 2
    rest = []
    VP.render(plan, lambda f: rest.append(f.index) or True, store=store, sample=_Room())
    assert rest == [2, 3]


def test_a_machine_with_no_room_defers_the_frames_instead_of_failing_them(store):
    class _Tight:
        ram_free_mb = 300
        busy = False
        on_battery = False

    plan = VP.plan_video("a beach", seconds=1, fps=4, width=128, height=128)
    made = []
    result = VP.render(plan, lambda f: made.append(f.index) or True, store=store, sample=_Tight())
    assert made == []
    assert result["source"] == "refused"
    assert "waiting" in (result["note"] or "").lower() or "RAM" in (result["note"] or "")


def test_describe_names_the_frame_count_and_the_peak():
    plan = VP.plan_video("a beach", seconds=2, fps=12, width=256, height=256)
    text = VP.describe(plan)
    assert "24 frame(s)" in text and "one frame" in text
    assert "no video plan" in VP.describe(None)
