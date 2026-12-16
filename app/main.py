"""Quart Application Factory and Entrypoint"""

from __future__ import annotations

import html
import os
from typing import Any

from quart import Quart, jsonify, render_template, request
from quart_cors import cors

from app.bot import bot_blueprint
from app.bot.telegram.bot import bot
from app.config import settings
from app.logger import log
from app.services.dictionary import DictionaryService
from app.site.client import site_client
from app.site.routes import site_blueprint


def create_app() -> Quart:
    """Creates and configures the Quart ASGI application instance."""
    app = Quart(__name__, template_folder="templates")

    # Configure CORS origins from environment with safe public defaults
    allowed_origins = [
        "https://torrua.github.io",
        "http://localhost:5173",
        "http://localhost:4173",
    ]
    cors_env = os.getenv("CORS_ORIGINS", "").strip()
    if cors_env:
        for origin in cors_env.split(","):
            cleaned = origin.strip()
            if cleaned and cleaned not in allowed_origins:
                allowed_origins.append(cleaned)

    app = cors(
        app,
        allow_origin=allowed_origins,
        allow_headers=["Content-Type", "Authorization", "X-Telegram-Init-Data"],
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    )
    app.config["DEBUG"] = settings.debug

    # Register blueprints
    app.register_blueprint(bot_blueprint, url_prefix="/bot")
    app.register_blueprint(site_blueprint, url_prefix="/site")

    @app.errorhandler(404)
    async def page_not_found(_):
        return await render_template("404.html"), 404

    @app.errorhandler(500)
    async def server_error(error):
        log.error("Internal server error: %s", error)
        return "Internal Server Error", 500

    @app.route("/", methods=["GET"])
    @app.route("/index")
    async def index():
        """Root landing page (or minimal bot info when accessed via bot.* host)."""
        host = (request.headers.get("X-Forwarded-Host") or request.host or "").split(":")[0].lower()
        if host.startswith("bot."):
            info = await _get_bot_info()
            if "application/json" in request.headers.get("Accept", ""):
                return jsonify(info)
            uname = html.escape(str(info.get("username") or ""))
            name = html.escape(str(info.get("first_name") or "Loglan Bot"))
            bot_id = html.escape(str(info.get("id") or ""))
            link = f'<p><a href="https://t.me/{uname}">@{uname}</a></p>' if uname else ""
            return (
                f"<!doctype html><html><head><meta charset='utf-8'><title>{name}</title></head>"
                "<body style='font-family:system-ui,sans-serif;max-width:480px;margin:3rem auto;padding:1rem'>"
                f"<h1>{name}</h1>{link}<p>ID: <code>{bot_id}</code></p><p>Status: ok (webhook)</p>"
                "</body></html>"
            )
        return await render_template("index.html")

    @app.after_serving
    async def shutdown() -> None:
        await DictionaryService.close()
        await site_client.close()

    return app


_bot_info_cache: dict[str, Any] | None = None


async def _get_bot_info() -> dict[str, Any]:
    global _bot_info_cache
    if _bot_info_cache is not None:
        return _bot_info_cache
    try:
        me = await bot.get_me()
        _bot_info_cache = {
            "id": me.id,
            "username": me.username,
            "first_name": me.first_name,
            "can_join_groups": me.can_join_groups,
            "supports_inline_queries": me.supports_inline_queries,
        }
    except Exception as exc:
        log.warning("Failed to fetch bot.get_me(): %s", exc)
        return {"id": None, "username": None, "first_name": "Loglan Bot"}
    return _bot_info_cache


if __name__ == "__main__":
    application = create_app()
    application.run(host=settings.host, port=settings.port)
