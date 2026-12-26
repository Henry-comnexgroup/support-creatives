"""muse-history H1: the earlier messages written into the prompt, the images numbered and cut."""

from app.modules.media.models import MediaItem
from app.modules.muse_bridge import history
from app.modules.muse_bridge.history import NO_VIDEO, Turn, build


def img(name: str) -> MediaItem:
    return MediaItem(original_name=name, kind="image", format="jpeg")


def names(items: list[MediaItem]) -> list[str]:
    return [item.original_name for item in items]


def test_no_earlier_message_leaves_the_prompt_and_images_alone():
    mine = [img("a.jpg")]
    built = build([], "Cảnh A", mine)
    assert (built.prompt, built.messages, built.dropped_images) == ("Cảnh A", 0, 0)
    assert built.images == mine


def test_earlier_messages_come_in_order_before_the_current_one():
    turns = [Turn("one", [img("1.jpg"), img("2.jpg")]), Turn("two", [])]
    built = build(turns, "three", [img("now.jpg")])
    lines = built.prompt.splitlines()
    assert lines[0] == history.LEAD
    assert lines[1:] == [
        "[1] User: one (reference images: Image 2, Image 3)",
        "[1] Result: video, 10 s",
        "[2] User: two",
        "[2] Result: video, 10 s",
        history.NOW,
        "three",
    ]
    assert (built.messages, built.dropped_images) == (2, 0)


def test_the_current_images_keep_numbers_one_to_k_and_the_list_follows_the_numbers():
    turns = [Turn("one", [img("old.jpg")])]
    built = build(turns, "now", [img("a.jpg"), img("b.jpg")])
    assert names(built.images) == ["a.jpg", "b.jpg", "old.jpg"]
    assert "(reference images: Image 3)" in built.prompt


def test_a_message_muse_refused_says_so():
    built = build([Turn("bad", [], NO_VIDEO)], "next", [])
    assert "[1] Result: Muse produced no video" in built.prompt


def test_never_more_than_nine_images_and_the_current_ones_always_stay():
    turns = [Turn("one", [img(f"o{n}.jpg") for n in range(6)]), Turn("two", [img("t.jpg")] * 1)]
    mine = [img(f"m{n}.jpg") for n in range(4)]
    built = build(turns, "now", mine)
    assert len(built.images) == 9
    assert names(built.images[:4]) == names(mine)
    assert built.dropped_images == 2  # the two oldest of the seven earlier images
    assert names(built.images[4:]) == ["o2.jpg", "o3.jpg", "o4.jpg", "o5.jpg", "t.jpg"]
    first = "[1] User: one (reference images: Image 5, Image 6, Image 7, Image 8; "
    assert first + "2 reference images omitted)" in built.prompt


def test_nine_current_images_leave_no_room_for_earlier_ones():
    built = build([Turn("one", [img("o.jpg")])], "now", [img(f"m{n}.jpg") for n in range(9)])
    assert len(built.images) == 9
    assert (built.dropped_images, built.messages) == (1, 1)
    assert f"User: one ({history.OMITTED_IMAGE})" in built.prompt


def test_only_the_newest_turns_are_kept():
    turns = [Turn(f"m{n}", []) for n in range(history.MAX_TURNS + 3)]
    built = build(turns, "now", [])
    assert built.messages == history.MAX_TURNS
    assert history.OMITTED_TURNS in built.prompt
    assert "User: m3\n" in built.prompt and "User: m2\n" not in built.prompt


def test_a_prompt_over_the_limit_loses_its_oldest_messages_first():
    long = "x" * 2000
    turns = [Turn(f"{n}{long}", []) for n in range(5)]
    built = build(turns, "now", [])
    assert len(built.prompt) <= history.MAX_PROMPT_CHARS
    assert 0 < built.messages < 5
    assert history.OMITTED_TURNS in built.prompt
    assert f"User: 4{long}" in built.prompt  # the newest survives


def test_a_current_message_too_long_for_any_history_goes_alone():
    built = build([Turn("one", [img("o.jpg")])], "y" * history.MAX_PROMPT_CHARS, [])
    assert built.prompt == "y" * history.MAX_PROMPT_CHARS
    assert (built.messages, built.dropped_images, built.images) == (0, 1, [])


def test_what_an_earlier_send_came_to_depends_on_what_it_asked_for():
    assert history.outcome(False, True) == history.VIDEO
    assert history.outcome(False, False) == history.NO_VIDEO
    assert history.outcome(True, True) == history.IMAGE
    assert history.outcome(True, False) == history.NO_IMAGE
    turns = [Turn("a", [], history.IMAGE), Turn("b", [], history.NO_IMAGE)]
    lines = build(turns, "c", []).prompt.splitlines()
    assert "[1] Result: image" in lines
    assert "[2] Result: Muse produced no image" in lines
