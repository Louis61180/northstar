from __future__ import annotations

import argparse
import asyncio
import json
import logging
from pathlib import Path

from .config import load_settings
from .followup import answer_followup
from .pipeline import VisualInspirationService, china_date
from .qq_format import format_analysis_chunks, format_intro
from .sources import UnsplashSource, NasaSource, MetSource


async def _demo(count: int, openid: str) -> int:
    settings = load_settings()
    service = VisualInspirationService(settings)
    session = await service.generate(openid, count=count)
    print(format_intro(session, min(3, len(session.cards))))
    print()
    if session.cards:
        for chunk in format_analysis_chunks(session.cards):
            print(chunk)
            print("\n" + "-" * 40 + "\n")
        out = settings.data_dir / f"demo-{china_date()}.md"
        out.write_text("\n\n".join(format_analysis_chunks(session.cards)), encoding="utf-8")
        print(f"已保存分析：{out}")
    print(f"session={session.id} cards={len(session.cards)}")
    return 0 if session.cards else 2


def _followup(question: str, openid: str) -> int:
    settings = load_settings()
    service = VisualInspirationService(settings)
    session = service.latest_session(openid)
    if not session:
        print("没有找到上一组图。先运行 `python -m northstar.cli demo`。")
        return 2
    print(answer_followup(session, question, settings.data_dir / "favorites.json"))
    service.store.save_session(session)
    return 0


async def _check() -> int:
    settings = load_settings()
    service = VisualInspirationService(settings)
    print("Northstar backend check")
    print(f"- data dir: {settings.data_dir}")
    print(f"- QQ configured: {settings.qq_configured} (sandbox={settings.qq_sandbox})")
    print(f"- send mode: {settings.qq_send_mode}")
    print(f"- unsplash key: {'yes' if settings.unsplash_access_key else 'no (skipped)'}")
    print(f"- vision provider: {settings.vision_provider}")
    print(f"- ollama available: {await service.analyzer.ollama.available()}")
    print(f"- db: {service.store.stats()}")
    print(f"- met: {MetSource(settings).institution}")
    print(f"- nasa: {NasaSource(settings).institution}")
    print(f"- unsplash: {'available (official API)' if UnsplashSource(settings).available else 'skipped (no key)'}")
    print("- trove: no public API; manual links only (automation disabled)")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Northstar visual inspiration backend")
    parser.add_argument("--log-level", default="INFO")
    sub = parser.add_subparsers(dest="command", required=True)

    demo = sub.add_parser("demo", help="fetch and analyse a set of images")
    demo.add_argument("--count", type=int, default=5)
    demo.add_argument("--openid", default="local-demo")

    follow = sub.add_parser("followup", help="ask a follow-up against the latest local set")
    follow.add_argument("question")
    follow.add_argument("--openid", default="local-demo")

    sub.add_parser("check", help="print environment and source status")
    sub.add_parser("bot", help="start the QQ official bot")
    sub.add_parser("serve", help="start the local FastAPI service")

    args = parser.parse_args(argv)
    logging.basicConfig(
        level=getattr(logging, str(args.log_level).upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    if args.command == "demo":
        return asyncio.run(_demo(args.count, args.openid))
    if args.command == "followup":
        return _followup(args.question, args.openid)
    if args.command == "check":
        return asyncio.run(_check())
    if args.command == "bot":
        from .qq_bot import run_bot

        run_bot()
        return 0
    if args.command == "serve":
        import uvicorn

        from .api import create_app

        uvicorn.run(create_app(), host="127.0.0.1", port=8765)
        return 0
    parser.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
