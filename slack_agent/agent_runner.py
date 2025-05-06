from logging import Logger

from google.adk.events import Event
from google.adk.runners import Runner
from google.adk.sessions import Session
from google.genai.types import Content, Part

# from slack_agent.agent import root_agent # main.py で runner に渡す想定
# from slack_agent.session_manager import session_service # main.py で runner に渡す想定

# APP_NAME = "slack_agent" # main.py から渡すか、ここで定義するか検討

# runner は main.py で初期化して渡す想定
# runner: Runner | None = None

# def initialize_runner(agent, app_name_val, session_service_val):
#     global runner, APP_NAME
#     APP_NAME = app_name_val
#     runner = Runner(
#         agent=agent,
#         app_name=APP_NAME,
#         session_service=session_service_val,
#     )


async def run_agent(
    runner_instance: Runner, # main.py から渡される Runner インスタンス
    session: Session,
    text: str,
    logger: Logger,
) -> str:
    """
    指定されたセッションとテキストでエージェントを実行し、最終応答を返します。
    """
    content = Content(role="user", parts=[Part(text=text)])
    final_response_text: str = "Error: Agent did not provide a response." # デフォルトのエラーメッセージを明示的にstr型に

    if not runner_instance:
        logger.error("Runner is not initialized.")
        return final_response_text

    async for resp in runner_instance.run_async(
        user_id=session.user_id, session_id=session.id, new_message=content
    ):
        if resp.is_final_response():
            if resp.content and resp.content.parts and resp.content.parts[0].text is not None:
                final_response_text = resp.content.parts[0].text
            elif resp.actions and resp.actions.escalate:
                error_msg = resp.error_message or 'No specific message'
                final_response_text = (
                    f"Agent escalated: {error_msg}"
                )
            # final_response_text が None のままになるケースを避けるため、
            # ここで break する前に必ず何らかの文字列が代入されるようにする。
            # もし resp.content.parts[0].text が None の場合や、escalate でない場合も考慮。
            # ただし、現状のロジックでは is_final_response() であれば上記いずれかの条件に合致する想定。
            # より堅牢にするなら、ループ終了後に final_response_text が初期値のままかチェックする。
            break
    return final_response_text
