import asyncio
import os
import re
from logging import Logger, getLogger

from dotenv import load_dotenv
from google.adk.events import Event
from google.adk.sessions import Session
from google.genai.types import Content, Part
from slack_bolt import BoltContext, BoltResponse
from slack_bolt.async_app import AsyncApp
from slack_bolt.context.say.async_say import AsyncSay
from slack_sdk.web.async_client import AsyncWebClient

from slack_agent.agent_runner import run_agent
from slack_agent.session_manager import get_or_create_session_for_message

logger = getLogger(__name__)
load_dotenv()

app = AsyncApp(token=os.environ["SLACK_BOT_TOKEN"])
APP_NAME = "slack_agent" # APP_NAME をここで定義


async def reaction_middleware(
    client: AsyncWebClient,
    channel_id: str,
    event: dict,
    context: BoltContext,
    logger: Logger,
    next,
):
    try:
        logger.info("Adding reaction")
        await client.reactions_add(
            channel=channel_id, name="eyes", timestamp=event["ts"]
        )
    except Exception as e:
        logger.error(e)

    async def remove_reaction():
        try:
            logger.info("Removing reaction")
            await client.reactions_remove(
                channel=channel_id, name="eyes", timestamp=event["ts"]
            )
        except Exception as e:
            logger.error(e)

    context["done"] = remove_reaction
    await next()


async def agent_processing_middleware(
    client: AsyncWebClient,
    context: BoltContext,
    message: dict,
    bot_user_id: str,
    channel_id: str,
    logger: Logger,
    app_instance: AsyncApp, # app インスタンスをミドルウェアに渡す
    next,
):
    message_ts: str = message["ts"]
    thread_ts: str = message.get("thread_ts", message_ts)
    context["thread_ts"] = thread_ts

    if not message.get("user"):
        logger.info("Ignoring because bot")
        return BoltResponse(status=200)

    text: str = message.get("text", "")
    # HTMLエスケープされたメンションを元に戻す
    is_app_mention = f"<@{bot_user_id}>" in text

    # 本文がない場合はスルー
    text = text.replace(f"<@{bot_user_id}>", "").strip()
    if not text:
        logger.info("Ignoring because no text")
        return BoltResponse(status=200)
    context["text"] = text

    # main.py から渡された app_name_for_agent を利用
    # app_name = app_instance.app_name_for_agent # type: ignore # APP_NAME を直接参照する
    # session_service_instance = app_instance.session_service_for_agent # type: ignore # session_manager から直接インポートするため不要

    session = await get_or_create_session_for_message(
        app_name=APP_NAME, # ここで定義された APP_NAME を使用
        user_id=channel_id,
        thread_ts=thread_ts,
        message=message,
        bot_user_id=bot_user_id,
        is_app_mention=is_app_mention,
        client=client,
        logger=logger,
    )
    if not session: # セッションが作成されなかった場合（メンションなし＆既存セッションなし）
        logger.info("Ignoring because not app mention and no existing session")
        return BoltResponse(status=200)
    context["session"] = session

    await next()


@app.message(middleware=[agent_processing_middleware, reaction_middleware])
async def message_handler(
    say: AsyncSay,
    context: BoltContext, # session, thread_ts, text を含む
    logger: Logger,
    app_instance: AsyncApp, # app インスタンスをハンドラに渡す
):
    session: Session = context["session"]
    thread_ts: str = context["thread_ts"]
    text: str = context["text"]
    done = context["done"]

    # main.py から渡された runner_instance を利用
    runner_instance = app_instance.runner_instance # type: ignore
    final_response_text = await run_agent(runner_instance, session, text, logger)

    logger.info(f"🤖 Agent response: {final_response_text}")
    response_message = f"{final_response_text}"
    await say(
        text=response_message,
        thread_ts=thread_ts,
    )
    await done()

# アプリケーションの起動は main.py で行う
# async def start():
#     if SLACK_APP_TOKEN := os.environ.get("SLACK_APP_TOKEN"):
#         from slack_bolt.adapter.socket_mode.async_handler import AsyncSocketModeHandler
#         logger.info("connecting with socket mode")
#         handler = AsyncSocketModeHandler(app, SLACK_APP_TOKEN)
#         await handler.start_async()
#     else:
#         app.start(port=int(os.environ.get("PORT", 3000)))

# if __name__ == "__main__":
#     asyncio.run(start())
