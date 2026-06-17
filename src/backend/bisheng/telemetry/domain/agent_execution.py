# 导入标准库：datetime 用于记录执行开始/结束时间
from datetime import datetime
# 导入类型提示：Optional 表示字段的值可以为 None
from typing import Optional

# 导入 SQLModel 的列类型和字段定义
from sqlmodel import Column, DateTime, Field, Float, Integer, JSON, String, Text

# 导入项目基类：所有数据库模型继承自 SQLModelSerializable
from bisheng.common.models.base import SQLModelSerializable
# 导入 UUID 生成函数：用于自动生成主键 ID
from bisheng.database.base import uuid_hex


# 定义 Agent 运行时执行记录的数据模型，table=True 表示这是一个数据库表
class AgentExecution(SQLModelSerializable, table=True):
    """Agent 运行时执行记录"""  # 模型的文档字符串
    __tablename__ = "agent_execution"  # 指定数据库中的表名

    # 主键：使用 uuid_hex 自动生成唯一的执行记录 ID
    id: str = Field(default_factory=uuid_hex, primary_key=True)
    # 工作流/会话 ID，建立索引用于快速查询
    flow_id: str = Field(sa_column=Column(String(64), index=True))
    # 对话 ID，建立索引用于快速查询
    chat_id: str = Field(sa_column=Column(String(64), index=True))
    # Agent 类型：assistant（助手）、linsight（灵犀）、autogen（自动生成）
    agent_type: str = Field(sa_column=Column(String(32)))
    # 执行状态：running（运行中）、success（成功）、failed（失败）
    status: str = Field(sa_column=Column(String(16)))  # 取值：running / success / failed

    # Agent 开始执行的时间，默认使用当前 UTC 时间
    start_time: datetime = Field(default_factory=datetime.utcnow, sa_column=Column(DateTime))
    # Agent 执行结束的时间，运行中时为 None
    end_time: Optional[datetime] = Field(default=None, sa_column=Column(DateTime))
    # 总耗时（秒），包含 LLM 调用、工具调用、等待等所有阶段
    total_duration: float = Field(default=0.0, sa_column=Column(Float))
    # LLM 调用累计耗时（秒），只统计 on_llm_start 到 on_llm_end 之间的时间
    llm_duration: float = Field(default=0.0, sa_column=Column(Float))
    # 工具调用累计耗时（秒），只统计 on_tool_start 到 on_tool_end 之间的时间
    tool_duration: float = Field(default=0.0, sa_column=Column(Float))

    # 累计输入 Token 数量（prompt 部分）
    prompt_tokens: int = Field(default=0, sa_column=Column(Integer))
    # 累计输出 Token 数量（completion 部分）
    completion_tokens: int = Field(default=0, sa_column=Column(Integer))
    # 累计总 Token 数量（prompt + completion）
    total_tokens: int = Field(default=0, sa_column=Column(Integer))

    # LLM 调用次数，每次 on_llm_start 触发时 +1
    llm_call_count: int = Field(default=0, sa_column=Column(Integer))
    # 工具调用次数，每次 on_tool_start 触发时 +1
    tool_call_count: int = Field(default=0, sa_column=Column(Integer))
    # 工具调用明细列表，JSON 格式，记录每次调用的名称、耗时和状态
    tool_calls_detail: Optional[dict] = Field(default=None, sa_column=Column(JSON))
    # 错误信息，仅在执行失败时写入，记录异常详情
    error_message: Optional[str] = Field(default=None, sa_column=Column(Text))

    # 本次执行使用的 LLM 模型名称，如 gpt-4 / qwen3 等
    model_name: Optional[str] = Field(default=None, sa_column=Column(String(128)))
    # 扩展字段，JSON 格式，预留用于存储未来需要追加的监控信息
    extra: Optional[dict] = Field(default=None, sa_column=Column(JSON))
