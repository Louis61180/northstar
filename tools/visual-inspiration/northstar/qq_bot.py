from __future__ import annotations

import logging
import re
import traceback
from typing import Any, Iterable

import botpy

from .config import Settings, load_settings
from .followup import answer_followup
from .models import ImageCard, SessionState
from .pipeline import VisualInspirationService, _mask
from .qq_format import (
    format_analysis_chunks,
    format_continue_empty,
    format_error,
    format_help,
    format_intro,
    format_markdown,
)

log = logging.getLogger(__name__)

TRIGGERS = ("开启今日视觉灵感", "今日视觉灵感", "视觉灵感", "来点视觉灵感")
CONTINUE = ("继续", "下一批", "继续发", "发完", "剩下的")
HELP = ("帮助", "help", "怎么用", "使用说明")


def _normalise(text: str) -> str:
    return re.sub(r"[\s，。！？,.!?~～]+", "", text or "").lower()


def _is_trigger(text: str) -> bool:
    normalised = _normalise(text)
    return any(_normalise(trigger) in normalised for trigger in TRIGGERS)


def _is_continue(text: str) -> bool:
    normalised = _normalise(text)
    if len(normalised) > 8:
        return False
    return any(_normalise(word) in normalised for word in CONTINUE)


def _is_help(text: str) -> bool:
    normalised = _normalise(text)
    return any(_normalise(word) in normalised for word in HELP)


class ReplyBudget:
    """QQ C2C allows at most four passive replies per inbound msg_id."""

    def __init__(self, client: "NorthstarBot", message: Any, limit: int = 4):
        self.client = client
        self.message = message
        self.limit = limit
        self.seq = 0

    @property
    def remaining(self) -> int:
        return max(0, self.limit - self.seq)

    async def text(self, content: str, *, split: bool = False, max_len: int = 1800) -> bool:
        if not content:
            return True
        parts = _chunk(content, max_len) if split else [content[:max_len]]
        sent = False
        for part in parts:
            if self.remaining <= 0:
                break
            self.seq += 1
            await self.message.reply(content=part, msg_seq=self.seq)
            sent = True
        return sent

    async def image(self, card: ImageCard) -> bool:
        if self.remaining <= 0:
            return False
        self.seq += 1
        media = await self.client.api.post_c2c_file(
            openid=self.message.author.user_openid,
            file_type=1,
            url=card.candidate.image_url,
        )
        file_info = (media or {}).get("file_info")
        if not file_info:
            raise RuntimeError(f"upload returned no file_info: {media}")
        await self.message.reply(
            msg_type=7,
            media={"file_info": file_info},
            msg_seq=self.seq,
        )
        return True

    async def markdown(self, content: str) -> bool:
        if self.remaining <= 0:
            return False
        self.seq += 1
        await self.message.reply(
            msg_type=2,
            markdown={"content": content, "force_verify_image_resource": True},
            msg_seq=self.seq,
        )
        return True


def _chunk(text: str, max_len: int = 1800) -> list[str]:
    text = text.strip()
    if len(text) <= max_len:
        return [text]
    parts: list[str] = []
    current = ""
    for line in text.splitlines():
        if len(current) + len(line) + 1 > max_len and current:
            parts.append(current.rstrip())
            current = ""
        current += line + "\n"
    if current.strip():
        parts.append(current.rstrip())
    return parts


class NorthstarBot(botpy.Client):
    def __init__(self, settings: Settings, service: VisualInspirationService, **kwargs):
        super().__init__(**kwargs)
        self.settings = settings
        self.service = service

    async def on_ready(self):
        log.info("QQ bot ready (sandbox=%s)", self.settings.qq_sandbox)

    async def on_c2c_message_create(self, message):
        openid = getattr(getattr(message, "author", None), "user_openid", "") or ""
        if self.settings.qq_owner_openid and openid != self.settings.qq_owner_openid:
            log.info("ignored c2c from non-owner openid=%s", _mask(openid))
            return
        if not self.service.store.mark_message_once(message.id, openid):
            log.info("duplicate msg_id ignored: %s", message.id)
            return

        text = (message.content or "").strip()
        log.info("c2c message from openid=%s len=%s", _mask(openid), len(text))

        try:
            if _is_trigger(text):
                await self._handle_generate(message, openid)
            elif _is_continue(text):
                await self._handle_continue(message, openid)
            elif _is_help(text):
                budget = ReplyBudget(self, message)
                await budget.text(format_help())
            else:
                await self._handle_followup(message, openid, text)
        except Exception as exc:  # noqa: BLE001 - keep the bot alive
            log.error("c2c handling failed: %s\n%s", exc, traceback.format_exc())
            try:
                budget = ReplyBudget(self, message)
                await budget.text(format_error("内部处理失败，已写入本机日志。"))
            except Exception:  # noqa: BLE001
                log.exception("failed to send error message")

    async def _handle_generate(self, message, openid: str):
        budget = ReplyBudget(self, message)
        session = await self.service.generate(openid)
        first_batch = min(3, len(session.cards))
        await budget.text(format_intro(session, first_batch))

        sent = 0
        for card in session.cards[:first_batch]:
            if budget.remaining <= 0:
                break
            try:
                await budget.image(card)
                sent += 1
            except Exception as exc:  # noqa: BLE001 - one image must not kill the batch
                log.warning("image send failed %s: %s", card.candidate.key, exc)
                break

        session.pending_index = sent
        self.service.store.save_session(session)

        if sent == 0:
            # Upload failed entirely: still give usable links without pretending images were sent.
            links = _links_text(session.cards)
            if budget.remaining > 0:
                await budget.text(links)
            return
        if sent < len(session.cards) and budget.remaining > 0:
            await budget.text("图片上传有中断。回复「继续」可以重试剩余图片。")

    async def _handle_continue(self, message, openid: str):
        session = self.service.latest_session(openid)
        if not session or not session.cards:
            budget = ReplyBudget(self, message)
            await budget.text(format_help())
            return
        budget = ReplyBudget(self, message)
        await self._send_pending(session, budget)
        self.service.store.save_session(session)

    async def _send_pending(self, session: SessionState, budget: ReplyBudget) -> None:
        cards = session.cards
        total = len(cards)

        # Leave room for the analysis chunks once images are nearly done.
        while session.pending_index < total:
            reserve = 0 if session.analysis_sent else 2
            if budget.remaining <= reserve:
                break
            card = cards[session.pending_index]
            try:
                await budget.image(card)
                session.pending_index += 1
            except Exception as exc:  # noqa: BLE001
                log.warning("image send failed %s: %s", card.candidate.key, exc)
                break

        if session.pending_index >= total and not session.analysis_sent:
            chunks = format_analysis_chunks(cards)
            for chunk in chunks:
                if budget.remaining <= 0:
                    break
                await budget.text(chunk)
            session.analysis_sent = True

        if session.pending_index < total and budget.remaining > 0:
            await budget.text(
                f"已发 {session.pending_index}/{total} 张。回复「继续」收剩下的图片。"
            )
        elif session.pending_index >= total and session.analysis_sent and budget.remaining > 0:
            await budget.text(format_continue_empty())

    async def _handle_followup(self, message, openid: str, text: str):
        session = self.service.latest_session(openid)
        if not session or not session.cards:
            budget = ReplyBudget(self, message)
            await budget.text(format_help())
            return
        answer = answer_followup(
            session, text, self.settings.data_dir / "favorites.json"
        )
        self.service.store.save_session(session)
        budget = ReplyBudget(self, message)
        await budget.text(answer, split=len(answer) > 1800)


def _links_text(cards: Iterable[ImageCard]) -> str:
    lines = ["图片上传没有成功，先把原始链接给你（都可以在手机浏览器打开）："]
    for index, card in enumerate(cards, start=1):
        c = card.candidate
        lines.append(f"{index}. 《{c.title}》")
        if c.page_url:
            lines.append(f"   {c.page_url}")
        lines.append(f"   {c.image_url}")
    return "\n".join(lines)


def run_bot(settings: Settings | None = None) -> None:
    settings = settings or load_settings()
    if not settings.qq_configured:
        raise SystemExit(
            "QQ_APPID / QQ_APPSECRET 未配置。请先在 q.qq.com 创建官方机器人，"
            "把两项写入 backend/.env（不要发给任何人），再启动。"
        )
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    service = VisualInspirationService(settings)
    client = NorthstarBot(
        settings,
        service,
        intents=botpy.Intents(public_messages=True),
        is_sandbox=settings.qq_sandbox,
        log_level=logging.INFO,
        bot_log=None,
    )
    log.info("starting QQ bot appid=%s sandbox=%s", _mask(settings.qq_appid), settings.qq_sandbox)
    client.run(appid=settings.qq_appid, secret=settings.qq_secret)


if __name__ == "__main__":
    run_bot()
