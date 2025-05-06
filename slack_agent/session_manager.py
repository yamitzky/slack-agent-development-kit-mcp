import re
from logging import Logger

from google.adk.events import Event
from google.adk.sessions import InMemorySessionService, Session
from google.genai.types import Content, Part
from slack_sdk.web.async_client import AsyncWebClient

# TODO: main.py から APP_NAME を渡すか、ここで定義するか検討
# APP_NAME = "slack_agent"

session_service = InMemorySessionService()


async def get_or_create_session_for_message(
    app_name: str,
    user_id: str, # channel_id
    thread_ts: str,
    message: dict,
    bot_user_id: str,
    is_app_mention: bool,
    client: AsyncWebClient,
    logger: Logger,
) -> Session | None:
    """
    メッセージに基づいてセッションを取得または作成します。
    メンションされておらず、既存のセッションもない場合は None を返します。
    """
    session = session_service.get_session(
        app_name=app_name, user_id=user_id, session_id=thread_ts
    )

    # メンションもされていないし作成もされていない場合は、スルー
    if not is_app_mention and not session:
        logger.info("Ignoring because not app mention and not session")
        return None

    # メンションされているがセッションがない場合は、作成、補完する
    if is_app_mention and not session:
        logger.info("Creating session")
        session = session_service.create_session(
            app_name=app_name, user_id=user_id, session_id=thread_ts
        )
        # スレッドがある場合は、スレッドを元に過去の会話を補完する
        if message.get("thread_ts"):
            try:
                logger.info(f"Getting thread history for {thread_ts}")
                response = await client.conversations_replies(
                    channel=message["channel"], ts=thread_ts, inclusive=True
                )

                if response["ok"] and response["messages"]:
                    # 古い順にメッセージを処理（最初のメッセージから順に。最終メッセージはここでは扱わない）
                    for msg_in_thread in response["messages"][:-1]:
                        text_in_thread: str = msg_in_thread.get("text", "")
                        # メンション部分を削除
                        text_in_thread = re.sub(r"<@[^>]+>", "", text_in_thread).strip()
                        if not text_in_thread:
                            continue
                        content = Content(
                            role="user"
                            if msg_in_thread.get("user") != bot_user_id
                            else "model",
                            parts=[Part(text=text_in_thread)],
                        )
                        session_service.append_event(
                            session=session,
                            event=Event(
                                content=content,
                                author="user"
                                if msg_in_thread.get("user") != bot_user_id
                                else app_name, # bot の場合は APP_NAME を author とする
                                timestamp=msg_in_thread["ts"],
                            ),
                        )
            except Exception as e:
                logger.error(f"Error retrieving thread history: {e}")
    return session
