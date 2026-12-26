"""Plans and their checklists, on the SQLite file (the tests never reach Atlas)."""

from destiny import store
from destiny.checklist import checklist


def test_a_plan_is_saved_with_nothing_ticked(user):
    plan_id = store.add_plan(user, "porto", "2027-03-01", "2027-03-04")
    [plan] = store.user_plans(user)
    assert plan["id"] == plan_id
    assert plan["city_id"] == "porto"
    assert plan["checked"] == []


def test_ticked_items_are_kept(user):
    plan_id = store.add_plan(user, "porto")
    store.set_plan_checked(user, plan_id, ["Food and drink: Francesinha"])
    assert store.get_plan(user, plan_id)["checked"] == ["Food and drink: Francesinha"]


def test_another_users_plan_cannot_be_read_changed_or_deleted(user):
    plan_id = store.add_plan(user, "porto")
    bruno, _ = store.create_user("bruno", "secret123")
    assert store.get_plan(bruno, plan_id) is None
    assert store.delete_plan(bruno, plan_id) is False
    store.set_plan_checked(bruno, plan_id, ["Places to visit: Ribeira"])
    assert store.get_plan(user, plan_id)["checked"] == []


def test_deleting_the_account_deletes_its_plans(user):
    store.add_plan(user, "porto")
    store.delete_user(user)
    assert store.user_plans(user) == []


def test_the_porto_checklist_comes_from_its_guide():
    items = checklist("porto")
    assert "Ribeira" in items["Places to visit"]
    assert "Francesinha" in items["Food and drink"]
    assert "Explore Ribeira" in items["Activities"]


def test_a_city_without_a_guide_has_no_checklist():
    assert checklist("atlantis") == {}
