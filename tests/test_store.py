"""The store's own rules, on the SQLite file (the tests never reach Atlas)."""

from destiny import store


def test_delete_user_removes_the_user_and_all_their_trips(user):
    store.delete_user(user)
    assert store.get_user(user) is None
    assert store.user_trips(user) == []
    assert store.login("ana", "secret123") is None


def test_delete_user_keeps_other_users_and_their_trips(user):
    bruno, _ = store.create_user("bruno", "secret123")
    assert bruno is not None
    store.add_trip(bruno, "porto", 4)
    store.delete_user(user)
    assert store.get_user(bruno) is not None
    assert len(store.user_trips(bruno)) == 1


def test_a_deleted_username_can_be_used_again_with_a_new_id(user):
    store.delete_user(user)
    new_id, error = store.create_user("ana", "another123")
    assert error is None
    assert new_id != user  # ids are never reused
