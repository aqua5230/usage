"""Read the today card's packaged artwork and fonts on demand."""

from __future__ import annotations

import base64
import json
import logging
from pathlib import Path
from typing import Any

from panels.payload import TODAY_SHARE_PALS, resolve_resource
from usage_common.i18n import packaged_resource_path

logger = logging.getLogger(__name__)


def _asset_uri(name: str, mime: str) -> str:
    path = Path(resolve_resource(name))
    if not path.is_file():
        path = packaged_resource_path(f"assets/{name}", path)
    data = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{data}"


def reply_today_share_assets(view: Any, message: dict[str, object]) -> None:
    request_id = message.get("requestId")
    if type(request_id) is not int:
        return
    pal = message.get("pal")
    assets = None
    if isinstance(pal, str) and pal in TODAY_SHARE_PALS:
        try:
            assets = {
                "scene": _asset_uri(f"panels/felt/scenes/{pal}_sign.webp", "image/webp"),
                "huninn": _asset_uri("fonts/share/huninn-share.woff2", "font/woff2"),
                "fredoka": _asset_uri("fonts/share/fredoka-share.woff2", "font/woff2"),
            }
        except OSError:
            logger.exception("Could not read today share assets for %s", pal)

    result = json.dumps({"requestId": request_id, "assets": assets})
    view.evaluateJavaScript_completionHandler_(
        f"window.usageTodayShareAssetsResult?.({result})", None
    )
