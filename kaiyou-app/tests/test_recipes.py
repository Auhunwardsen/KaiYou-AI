"""Recipes: a sequence that worked is saved, found again by goal, adapted, and only then replayed."""
import pytest

from kaiyou import hexstore, recipes as R, workplan as W


@pytest.fixture()
def store(tmp_path):
    return hexstore.HexStore(str(tmp_path / "knowledge.hex"))


def _plan(title="make a PBR metal material"):
    plan = W.make_plan(title, [W.Step("blender", "make_material", out="metal.blend",
                                      extra={"roughness": 0.2})], check=False)
    plan.status = "done"
    return plan


def test_a_finished_plan_becomes_a_recipe(store):
    recipe = R.learn_from(_plan(), store=store)
    assert recipe is not None and recipe.name == "pbr-metal-material"
    assert recipe.steps[0]["op"] == "make_material" and "recipe:pbr-metal-material" in store.keys()


def test_an_unfinished_plan_is_not_saved(store):
    plan = _plan()
    plan.status = "failed"
    assert R.learn_from(plan, store=store) is None
    assert R.all_recipes(store=store) == []


def test_the_same_recipe_is_bumped_not_duplicated(store):
    R.learn_from(_plan(), store=store)
    recipe = R.learn_from(_plan(), store=store)
    assert recipe.uses == 2 and len(R.all_recipes(store=store)) == 1


def test_find_matches_a_goal_with_different_wording(store):
    R.learn_from(_plan(), store=store)
    found = R.find("PBR metal material in Blender", store=store)
    assert found is not None and found.name == "pbr-metal-material"


def test_adapt_replaces_only_what_was_named(store):
    recipe = R.learn_from(_plan(), store=store)
    steps = R.adapt(recipe, {"out": "gold.blend", "extra": {"metallic": 1.0}})
    assert steps[0].out == "gold.blend"
    assert steps[0].extra == {"roughness": 0.2, "metallic": 1.0}


def test_an_unknown_field_is_refused(store):
    recipe = R.learn_from(_plan(), store=store)
    with pytest.raises(ValueError):
        R.adapt(recipe, {"nope": 1})


def test_plan_from_a_recipe_is_a_real_plan(store):
    recipe = R.learn_from(_plan(), store=store)
    plan = R.plan_from(recipe, overrides={"out": "gold.blend"}, store=store, check=False)
    assert plan.steps[0].out == "gold.blend" and plan.title == recipe.goal


def test_forget_removes_one_recipe(store):
    R.learn_from(_plan(), store=store)
    assert R.forget("pbr-metal-material", store=store) is True
    assert R.all_recipes(store=store) == []
    assert R.forget("pbr-metal-material", store=store) is False
