from __future__ import annotations

import pytest

from northstar.qq_bot import ReplyBudget
from tests.test_core import make_card


class FakeAPI:
    async def post_c2c_file(self, **kwargs):
        return {"file_info": "fake-file-info"}


class FakeClient:
    api = FakeAPI()


class FakeMessage:
    def __init__(self):
        self.id = "msg-1"
        self.content = "开启今日视觉灵感"
        self.author = type("Author", (), {"user_openid": "openid-1"})()
        self.replies = []

    async def reply(self, **kwargs):
        self.replies.append(kwargs)
        return {"id": f"reply-{len(self.replies)}"}


@pytest.mark.asyncio
async def test_c2c_reply_budget_and_media_messages():
    message = FakeMessage()
    budget = ReplyBudget(FakeClient(), message, limit=4)
    assert await budget.text("intro") is True
    assert await budget.image(make_card("1")) is True
    assert await budget.image(make_card("2")) is True
    assert await budget.image(make_card("3")) is True
    assert budget.remaining == 0
    assert await budget.image(make_card("4")) is False
    assert len(message.replies) == 4
    assert message.replies[0]["content"] == "intro"
    assert message.replies[1]["msg_type"] == 7
    assert message.replies[1]["media"]["file_info"] == "fake-file-info"
    assert [reply["msg_seq"] for reply in message.replies] == [1, 2, 3, 4]


@pytest.mark.asyncio
async def test_second_batch_two_images_plus_two_texts():
    message = FakeMessage()
    budget = ReplyBudget(FakeClient(), message, limit=4)
    assert await budget.image(make_card("4")) is True
    assert await budget.image(make_card("5")) is True
    assert await budget.text("analysis-1") is True
    assert await budget.text("analysis-2") is True
    assert len(message.replies) == 4
