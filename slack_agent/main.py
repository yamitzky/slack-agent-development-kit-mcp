import asyncio
import os
from logging import Logger, getLogger # Logger をインポート

from dotenv import load_dotenv
from google.adk.runners import Runner
from slack_bolt import BoltContext
# slack_interaction から app をインポートする
from slack_bolt.async_app import AsyncApp
from slack_sdk.web.async_client import AsyncWebClient

from slack_agent.agent import root_agent
from slack_agent.agent_runner import run_agent # run_agent をインポート
from slack_agent.session_manager import (
    get_or_create_session_for_message,
    session_service,  # session_manager から session_service をインポート
)
# app とミドルウェアをインポート
from slack_agent.slack_interaction import (
    app,
    reaction_middleware,
    APP_NAME, # SLACK_INTERACTION_APP_NAME ではなく APP_NAME を直接インポート
    # agent_processing_middleware, # slack_interaction.py に定義を移す
    # message_handler # slack_interaction.py に定義を移す
)

logger = getLogger(__name__)
load_dotenv()

# APP_NAME は slack_interaction からインポートしたものをそのまま使用
# APP_NAME = SLACK_INTERACTION_APP_NAME # この行は不要になる


# agent_processing_middleware と message_handler は slack_interaction.py に実装を移し、
# main.py から必要な情報を渡す形にする。
# Bolt のミドルウェアやリスナーの context を活用する。

async def main():
    agent_instance, exit_stack = await root_agent
    runner_instance = Runner(
        agent=agent_instance,
        app_name=APP_NAME,
        session_service=session_service,
    )

    # slack_interaction.py のミドルウェアやハンドラが runner_instance や APP_NAME を
    # 利用できるように、context に追加する処理を Bolt のリスナー呼び出し前に行う。
    # Bolt では、リスナーが呼び出される際に context オブジェクトが生成される。
    # グローバルな app オブジェクトに直接値を設定する代わりに、
    # ミドルウェアチェーンの最初の段階で context に必要な情報を追加する。
    # または、リスナー関数内で app オブジェクトのプロパティとしてアクセスできるようにする。
    # ここでは、slack_interaction.py 側で app オブジェクトに属性として持たせる方法を検討する。
    # (ただし、これは Bolt の標準的な使い方ではない可能性に注意)
    # よりクリーンなのは、ミドルウェアで context に詰める方法。

    # slack_interaction.py 側で app オブジェクトのカスタム属性として格納することを想定
    app.runner_instance = runner_instance  # type: ignore
    app.app_name_for_agent = APP_NAME  # type: ignore # slack_interaction.APP_NAME を使う
    app.session_service_for_agent = session_service  # type: ignore

    if SLACK_APP_TOKEN := os.environ.get("SLACK_APP_TOKEN"):
        from slack_bolt.adapter.socket_mode.async_handler import AsyncSocketModeHandler

        logger.info("connecting with socket mode")
        handler = AsyncSocketModeHandler(app, SLACK_APP_TOKEN)
        await handler.start_async()
    else:
        logger.info(f"SLACK_APP_TOKEN not found. Please run with Socket Mode or an ASGI server.")
        logger.info(f"Example for ASGI: uvicorn slack_agent.slack_interaction:app --port {os.environ.get('PORT', 3000)}")

    await exit_stack.aclose()


if __name__ == "__main__":
    asyncio.run(main())
