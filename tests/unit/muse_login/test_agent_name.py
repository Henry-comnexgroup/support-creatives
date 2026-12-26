"""muse-login T7: the agent's name read from "Reset <name>" (assumption 9, step 4)."""

import pytest

from app.modules.muse_login.actions import agent_name_from
from app.modules.muse_login.errors import ActionFailed


@pytest.mark.parametrize(
    ("text", "name"),
    [
        ("Reset Muse", "Muse"),
        ("  Reset  Jelly Bean ", "Jelly Bean"),
        ("Reset Muse\nDeletes the agent's memory", "Muse"),
        ("\n  Reset Muse  \n", "Muse"),
    ],
)
def test_the_word_reset_in_front_is_cut(text: str, name: str) -> None:
    assert agent_name_from(text) == name


@pytest.mark.parametrize("text", ["Reset", "  Reset  ", "Delete Muse", "reset Muse", ""])
def test_text_without_a_name_after_reset_is_refused(text: str) -> None:
    with pytest.raises(ActionFailed, match="Không đọc được tên agent"):
        agent_name_from(text)
