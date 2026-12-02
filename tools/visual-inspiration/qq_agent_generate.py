"""DSH QQ agent entry point.

Generates five curated images and prints one JSON object to stdout. DSH should
then send each `local_path` with its built-in `qqbot_send_file` tool.

Usage (from the QQ agent's working directory):
    <venv-python> qq_agent_generate.py --data-dir "<cwd>/northstar-data"

Keeping the data dir inside the QQ agent cwd makes every image path pass the
plugin's sendFile path allowlist (media + cwd + extraRoots).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))


def _prepare_env(data_dir: str | None) -> Path:
    target = Path(
        data_dir
        or os.environ.get("NORTHSTAR_DATA_DIR")
        or (Path.home() / ".dsh-qqbot" / "workspace" / "northstar-data")
    ).expanduser().resolve()
    target.mkdir(parents=True, exist_ok=True)
    os.environ["NORTHSTAR_DATA_DIR"] = str(target)
    return target


async def _run(data_dir: Path, count: int) -> dict:
    # Import after NORTHSTAR_DATA_DIR is set; config reads env at import time.
    from northstar.config import load_settings
    from northstar.pipeline import VisualInspirationService

    settings = load_settings()
    service = VisualInspirationService(settings)
    session = await service.generate("qq-dsh", count=count)
    cards = []
    for index, card in enumerate(session.cards, start=1):
        c = card.candidate
        cards.append(
            {
                "index": index,
                "slot": card.slot_label,
                "title": c.title,
                "author": c.author,
                "institution": c.institution,
                "source": c.source,
                "page_url": c.page_url,
                "image_url": c.image_url,
                "license": c.license_name,
                "license_url": c.license_url,
                "local_path": card.local_path,
                "analysis_source": card.analysis_source,
                "analysis": card.analysis,
                "palette": [
                    {"hex": item.get("hex"), "name": item.get("name"), "share": item.get("share")}
                    for item in (card.palette or [])[:5]
                ],
            }
        )
    payload = {
        "ok": bool(cards),
        "requested": count,
        "produced": len(cards),
        "source_health": getattr(service, "last_health", {}),
        "session_id": session.id,
        "themes": session.themes,
        "cards": cards,
        "curator": (
            "── NORTHSTAR CURATOR ──\n"
            f"今日 {len(cards)} 张里，哪一张的留白或配色最吸引你？\n"
            f"· 回复 [1~{len(cards)}]：深度拆解构图网格、光影与配色\n"
            f"· 回复 [借鉴 1~{len(cards)}]：迁移到 Northstar 首页或卡片\n"
            f"· 回复 [收藏 1~{len(cards)}]：存入本地灵感库（不改正式视觉规范）"
        ),
    }
    (data_dir / "latest.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return payload


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--count", type=int, default=6)
    parser.add_argument("--data-dir", default="")
    parser.add_argument("--selftest", action="store_true", help="只做各图片源健康自检，不生成")
    args = parser.parse_args()
    data_dir = _prepare_env(args.data_dir or None)
    if args.selftest:
        try:
            from northstar.config import load_settings
            from northstar.sources import selftest

            payload = asyncio.run(selftest(load_settings()))
        except Exception as exc:  # noqa: BLE001 - machine-readable failure
            print(json.dumps({"ok": False, "error": f"{type(exc).__name__}: {exc}"}, ensure_ascii=False))
            return 2
        print(json.dumps(payload, ensure_ascii=False))
        return 0 if payload.get("ok") else 2
    try:
        payload = asyncio.run(_run(data_dir, max(1, min(args.count, 8))))
    except Exception as exc:  # noqa: BLE001 - DSH needs a machine-readable failure
        print(json.dumps({"ok": False, "error": f"{type(exc).__name__}: {exc}"}, ensure_ascii=False))
        return 2
    print(json.dumps(payload, ensure_ascii=False))
    return 0 if payload.get("ok") else 2


if __name__ == "__main__":
    raise SystemExit(main())
