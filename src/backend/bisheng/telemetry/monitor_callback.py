# 导入 time 模块：用于记录各个阶段的开始时间和计算耗时
import time
# 导入 datetime：用于将时间戳转换为数据库可存储的 datetime 对象
from datetime import datetime
# 导入类型提示：用于方法参数和返回值的类型标注
from typing import Any, Dict, List, Optional, Union

# 导入 LangChain 异步回调基类：AgentMonitorCallback 继承自它
from langchain.callbacks.base import AsyncCallbackHandler
# 导入 LangChain 数据模型：LLMResult 包含 token 用量，AgentFinish 表示 Agent 结束
from langchain.schema import AgentFinish, LLMResult
# 导入 AgentAction：表示 Agent 决定执行的操作（当前未使用，保留为扩展点）
from langchain.schema.agent import AgentAction
# 导入 loguru 日志库：用于记录监控日志
from loguru import logger

# 导入项目同步数据库会话管理器：用于在 _persist 中获取数据库连接
from bisheng.core.database.manager import get_sync_db_session
# 导入 Agent 执行记录数据模型：用于创建要写入数据库的记录对象
from bisheng.telemetry.domain.agent_execution import AgentExecution


# 定义 Agent 监控回调类，继承自 LangChain 的 AsyncCallbackHandler
class AgentMonitorCallback(AsyncCallbackHandler):
    """采集 Agent 运行时指标：耗时、token、调用次数，写入 agent_execution 表"""

    # 初始化方法：在 Agent 开始执行时创建实例
    def __init__(
        self,
        flow_id: str,         # 工作流/技能 ID，用于关联到具体的业务场景
        chat_id: str,         # 对话 ID，用于关联到一次对话会话
        agent_type: str = "assistant",  # Agent 类型，默认为 assistant
        model_name: str = "", # LLM 模型名称，如 gpt-4 / qwen3 等
        user_id: int = None,  # 触发执行的用户 ID（可选）
    ):
        # 保存传入的业务标识信息
        self.flow_id = flow_id          # 工作流 ID，用于数据库记录关联
        self.chat_id = chat_id          # 对话 ID，用于数据库记录关联
        self.agent_type = agent_type    # Agent 类型标识
        self.model_name = model_name    # 模型名称标识
        self.user_id = user_id          # 用户 ID（可选）

        # 记录 Agent 整体开始时间，用于计算 total_duration
        self.start_time = time.time()
        # 记录单次 LLM 调用的开始时间，每次 on_llm_start 时更新
        self.llm_start_time: Optional[float] = None
        # 字典结构，用 run_id 的 hex 值作为 key，存储每次工具调用的开始时间
        self.tool_start_times: Dict[str, float] = {}

        # 以下为累计计数器，初始值为 0
        self.llm_call_count = 0        # LLM 调用次数计数器
        self.tool_call_count = 0       # 工具调用次数计数器
        self.prompt_tokens = 0         # 累计输入 Token 数
        self.completion_tokens = 0     # 累计输出 Token 数
        self.total_tokens = 0          # 累计总 Token 数
        self.llm_duration = 0.0        # LLM 调用累计耗时（秒）
        self.tool_duration = 0.0       # 工具调用累计耗时（秒）
        self.status = "running"        # 当前执行状态，初始为 running
        self.error_message: Optional[str] = None  # 错误信息，失败时写入
        self.tool_calls_detail: List[dict] = []   # 工具调用明细列表，每条包含名称、耗时和状态

        # 记录监控启动日志
        logger.info(
            f"[Monitor] start flow_id={flow_id} chat_id={chat_id} type={agent_type}"
        )

    # ═══════════════ LLM 生命周期事件 ═══════════════

    # LLM 开始调用时触发：记录开始时间并累加调用次数
    async def on_llm_start(
        self, serialized: Dict[str, Any], prompts: List[str], **kwargs: Any
    ) -> None:
        self.llm_start_time = time.time()  # 记录本次 LLM 调用的开始时间
        self.llm_call_count += 1           # LLM 调用次数 +1

    # LLM 调用结束时触发：计算耗时并累加 Token 用量
    async def on_llm_end(self, response: LLMResult, **kwargs: Any) -> None:
        # 如果有记录开始时间（正常配对），则计算本次 LLM 耗时
        if self.llm_start_time:
            self.llm_duration += time.time() - self.llm_start_time  # 累加 LLM 耗时
            self.llm_start_time = None  # 重置开始时间，防止重复计算
        # 从 LLMResult.llm_output 中提取 token_usage，如果为 None 则用空字典兜底
        usage = (response.llm_output or {}).get("token_usage") or {}
        self.prompt_tokens += usage.get("prompt_tokens", 0)          # 累加输入 Token
        self.completion_tokens += usage.get("completion_tokens", 0)  # 累加输出 Token
        self.total_tokens += usage.get("total_tokens", 0)            # 累加总 Token

    # LLM 调用出错时触发：同样计算已产生的耗时（不丢失已消耗的时间）
    async def on_llm_error(
        self, error: Union[Exception, KeyboardInterrupt], **kwargs: Any
    ) -> None:
        if self.llm_start_time:
            self.llm_duration += time.time() - self.llm_start_time  # 累加 LLM 耗时
            self.llm_start_time = None  # 重置开始时间

    # ═══════════════ Tool 生命周期事件 ═══════════════

    # 工具调用开始时触发：记录该工具的开始时间并累加调用次数
    async def on_tool_start(
        self, serialized: Dict[str, Any], input_str: str, **kwargs: Any
    ) -> None:
        run_id = kwargs.get("run_id")  # 获取 LangChain 生成的唯一 run_id
        if run_id:
            # 用 run_id.hex 作为 key，存储该工具调用的开始时间
            self.tool_start_times[run_id.hex] = time.time()
        self.tool_call_count += 1  # 工具调用次数 +1

    # 工具调用结束时触发：计算该工具耗时并记录明细
    async def on_tool_end(self, output: str, **kwargs: Any) -> None:
        run_id = kwargs.get("run_id")  # 获取 run_id 用于匹配开始时间
        name = kwargs.get("name", "unknown")  # 获取工具名称，未知时显示 unknown
        # 确认 run_id 存在且与 on_tool_start 记录的开始时间匹配
        if run_id and run_id.hex in self.tool_start_times:
            # 计算耗时 = 当前时间 - 该工具的开始时间（弹出后不影响后续查询）
            elapsed = time.time() - self.tool_start_times.pop(run_id.hex)
            self.tool_duration += elapsed  # 累加到工具总耗时
            # 记录本次工具调用的明细信息
            self.tool_calls_detail.append({
                "name": name,                          # 工具名称
                "duration": round(elapsed, 3),         # 耗时（秒），保留 3 位小数
                "status": "success"                    # 执行状态：成功
            })

    # 工具调用出错时触发：计算耗时并记录错误信息
    async def on_tool_error(
        self, error: Union[Exception, KeyboardInterrupt], **kwargs: Any
    ) -> None:
        run_id = kwargs.get("run_id")  # 获取 run_id
        name = kwargs.get("name", "unknown")  # 获取工具名称
        if run_id and run_id.hex in self.tool_start_times:
            elapsed = time.time() - self.tool_start_times.pop(run_id.hex)
            self.tool_duration += elapsed  # 累加耗时
            # 记录错误明细，截取前 200 字符防止错误信息过长
            self.tool_calls_detail.append({
                "name": name,                          # 工具名称
                "duration": round(elapsed, 3),         # 耗时（秒）
                "status": "error",                     # 执行状态：失败
                "error": str(error)[:200],             # 错误信息，截断到 200 字符
            })

    # ═══════════════ Agent 生命周期事件 ═══════════════

    # Agent 执行动作时触发（如决定调用某个工具），当前不做额外处理
    async def on_agent_action(self, action: AgentAction, **kwargs: Any) -> None:
        pass  # 保留为扩展点，未来可在此处记录 Agent 决策日志

    # Agent 正常完成时触发：标记成功并写入数据库
    async def on_agent_finish(self, finish: AgentFinish, **kwargs: Any) -> None:
        self.status = "success"  # 将状态从 running 更新为 success
        self._persist()          # 调用持久化方法写入数据库

    # ═══════════════ Chain 生命周期事件 ═══════════════

    # Chain 执行出错时触发：标记失败并写入数据库
    async def on_chain_error(
        self, error: Union[Exception, KeyboardInterrupt], **kwargs: Any
    ) -> None:
        self.status = "failed"                # 将状态从 running 更新为 failed
        self.error_message = str(error)[:500] # 保留错误信息，截断到 500 字符防止过长
        self._persist()                       # 即使失败也写入数据库，确保问题可追溯

    # ═══════════════ 数据汇总与持久化 ═══════════════

    # 生成监控数据的汇总字典，供 API 查询和日志输出使用
    def get_summary(self) -> dict:
        return {
            "flow_id": self.flow_id,                                  # 工作流 ID
            "chat_id": self.chat_id,                                  # 对话 ID
            "agent_type": self.agent_type,                            # Agent 类型
            "status": self.status,                                    # 执行状态
            "total_duration": round(time.time() - self.start_time, 3),# 总耗时（秒）
            "llm_duration": round(self.llm_duration, 3),              # LLM 累计耗时（秒）
            "tool_duration": round(self.tool_duration, 3),            # 工具累计耗时（秒）
            "llm_call_count": self.llm_call_count,                    # LLM 调用次数
            "tool_call_count": self.tool_call_count,                  # 工具调用次数
            "prompt_tokens": self.prompt_tokens,                      # 输入 Token 数
            "completion_tokens": self.completion_tokens,              # 输出 Token 数
            "total_tokens": self.total_tokens,                        # 总 Token 数
            "model_name": self.model_name,                            # 模型名称
            "error_message": self.error_message,                      # 错误信息
        }

    # 私有方法：将监控数据同步写入数据库
    def _persist(self) -> None:
        """同步写入数据库"""  # 方法说明：因为 get_sync_db_session 是同步上下文管理器
        try:
            # 先获取最新的汇总数据
            summary = self.get_summary()
            # 使用同步数据库会话上下文管理器，自动管理连接和事务
            with get_sync_db_session() as session:
                # 构造 AgentExecution ORM 对象
                record = AgentExecution(
                    flow_id=summary["flow_id"],                        # 工作流 ID
                    chat_id=summary["chat_id"],                        # 对话 ID
                    agent_type=summary["agent_type"],                  # Agent 类型
                    status=summary["status"],                          # 执行状态
                    start_time=datetime.fromtimestamp(self.start_time),# 开始时间
                    end_time=datetime.utcnow(),                        # 结束时间为当前 UTC 时间
                    total_duration=summary["total_duration"],          # 总耗时
                    llm_duration=summary["llm_duration"],              # LLM 耗时
                    tool_duration=summary["tool_duration"],            # 工具耗时
                    prompt_tokens=summary["prompt_tokens"],            # 输入 Token
                    completion_tokens=summary["completion_tokens"],    # 输出 Token
                    total_tokens=summary["total_tokens"],              # 总 Token
                    llm_call_count=summary["llm_call_count"],          # LLM 调用次数
                    tool_call_count=summary["tool_call_count"],        # 工具调用次数
                    tool_calls_detail=self.tool_calls_detail,          # 工具调用明细
                    error_message=summary["error_message"],            # 错误信息
                    model_name=summary["model_name"],                  # 模型名称
                )
                # 将记录添加到会话（此时还未提交）
                session.add(record)
                # 提交事务，将数据实际写入数据库
                session.commit()
            # 记录持久化成功日志
            logger.info(
                f"[Monitor] persisted flow_id={self.flow_id} "
                f"status={self.status} duration={summary['total_duration']}s "
                f"tokens={summary['total_tokens']}"
            )
        except Exception as e:
            # 捕获所有异常，防止监控回调本身影响主业务流程
            logger.error(f"[Monitor] persist failed: {e}")
