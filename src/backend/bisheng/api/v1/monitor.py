# 导入 datetime 相关类：用于计算时间范围（最近 N 小时、最近 5 分钟）
from datetime import datetime, timedelta
# 导入 Optional 类型提示：表示查询参数可选
from typing import Optional

# 导入 FastAPI 组件：APIRouter 定义路由，Query 定义查询参数
from fastapi import APIRouter, Query
# 导入 loguru 日志库
from loguru import logger
# 导入 SQLAlchemy 聚合函数：func.count（计数）、func.sum（求和）、func.avg（平均值）
# case 用于条件聚合（如只统计 status=success 的记录数）
from sqlalchemy import func, case

# 导入项目统一响应格式：resp_200 封装了 200 状态码和标准响应体
from bisheng.api.v1.schemas import resp_200
# 导入同步数据库会话管理器：用于在 API 中执行数据库查询
from bisheng.core.database.manager import get_sync_db_session
# 导入 Agent 执行记录数据模型：用于 ORM 查询
from bisheng.telemetry.domain.agent_execution import AgentExecution

# 创建路由实例，prefix="/monitor" 表示所有接口路径以 /monitor 开头
router = APIRouter(prefix="/monitor", tags=["monitor"])


# 接口 1：获取 Agent 运行汇总指标（成功率、平均耗时、Token 消耗）
@router.get("/agents/summary")
def get_agent_summary(
    # 查询参数 hours：统计最近 N 小时的数据，默认 24，范围 1-720
    hours: int = Query(24, ge=1, le=720, description="统计最近 N 小时"),
    # 查询参数 agent_type：按 Agent 类型过滤，可选
    agent_type: Optional[str] = Query(None, description="agent 类型: assistant / linsight / autogen"),
):
    """Agent 运行汇总：成功率、平均耗时、token 消耗"""  # 接口文档说明
    # 计算查询的起始时间：当前时间减去 N 小时
    since = datetime.utcnow() - timedelta(hours=hours)

    # 使用同步数据库会话
    with get_sync_db_session() as session:
        # 构造聚合查询：统计多条记录的关键指标
        row = session.query(
            # total_runs：时间段内的总执行次数
            func.count(AgentExecution.id).label("total_runs"),
            # success_count：status 为 success 的记录数（用 case 条件计数）
            func.sum(case((AgentExecution.status == "success", 1), else_=0)).label("success_count"),
            # failed_count：status 为 failed 的记录数
            func.sum(case((AgentExecution.status == "failed", 1), else_=0)).label("failed_count"),
            # avg_duration：平均每次执行耗时（秒）
            func.avg(AgentExecution.total_duration).label("avg_duration"),
            # avg_tokens：平均每次 Token 消耗
            func.avg(AgentExecution.total_tokens).label("avg_tokens"),
            # total_tokens：时间段内累计 Token 消耗
            func.sum(AgentExecution.total_tokens).label("total_tokens"),
            # total_llm_duration：时间段内 LLM 调用总耗时
            func.sum(AgentExecution.llm_duration).label("total_llm_duration"),
        ).filter(
            # 过滤条件：只统计开始时间在 since 之后的记录
            AgentExecution.start_time >= since
        )

        # 如果指定了 agent_type 过滤条件，追加到查询
        if agent_type:
            row = row.filter(AgentExecution.agent_type == agent_type)

        # 执行查询，获取聚合结果的第一行
        result = row.first()
        # 获取总执行次数（如果为 None 则视为 0）
        total = result.total_runs or 0

        # 返回封装的统一响应
        return resp_200({
            "period_hours": hours,             # 统计时间范围（小时）
            "total_runs": total,               # 总执行次数
            "success_count": result.success_count or 0,  # 成功次数
            "failed_count": result.failed_count or 0,    # 失败次数
            # 成功率：成功次数 / 总次数 * 100，保留两位小数
            "success_rate": round((result.success_count or 0) / total * 100, 2) if total > 0 else 0,
            "avg_duration_seconds": round(result.avg_duration or 0, 2),  # 平均耗时（秒）
            "avg_tokens_per_run": round(result.avg_tokens or 0, 0),      # 平均 Token/次
            "total_tokens": result.total_tokens or 0,                    # 总 Token 消耗
            # LLM 耗时占比：LLM 耗时 / (平均耗时 * 次数) * 100
            "llm_time_pct": round(
                (result.total_llm_duration or 0)
                / max((result.avg_duration or 0) * total, 0.001) * 100, 1
            ),
        })


# 接口 2：获取当前正在运行的 Agent
@router.get("/agents/running")
def get_running_agents():
    """当前正在运行的 Agent（过去 5 分钟有活动的记录）"""  # 接口文档说明
    # 计算起始时间：当前时间减去 5 分钟
    since = datetime.utcnow() - timedelta(minutes=5)

    # 使用同步数据库会话
    with get_sync_db_session() as session:
        # 查询条件：开始时间在最近 5 分钟内，且状态仍为 running
        records = session.query(AgentExecution).filter(
            AgentExecution.start_time >= since,  # 最近 5 分钟内有活动的
            AgentExecution.status == "running",  # 仍在运行中
        ).order_by(
            # 按开始时间倒序排列，最新启动的排在最前面
            AgentExecution.start_time.desc()
        ).limit(50).all()  # 最多返回 50 条，防止数据量过大

        # 将 ORM 对象转换为字典列表返回
        return resp_200([
            {
                "execution_id": r.id,       # 执行记录 ID
                "flow_id": r.flow_id,       # 工作流 ID
                "agent_type": r.agent_type, # Agent 类型
                "model_name": r.model_name, # 使用的模型名称
                # 开始时间，格式化为 ISO 8601 字符串
                "start_time": r.start_time.isoformat() if r.start_time else None,
                # 已运行时间（秒）：当前时间 - 开始时间
                "elapsed_seconds": round(
                    (datetime.utcnow() - r.start_time).total_seconds(), 1
                ) if r.start_time else 0,
                "llm_calls": r.llm_call_count,    # 已完成的 LLM 调用次数
                "tool_calls": r.tool_call_count,  # 已完成的工具调用次数
                "tokens_used": r.total_tokens,    # 已消耗的 Token 数
            }
            for r in records  # 对每条查询结果生成一个字典
        ])


# 接口 3：获取最近的执行记录列表
@router.get("/agents/recent")
def get_recent_executions(
    # 查询参数 limit：返回条数，默认 20，范围 1-100
    limit: int = Query(20, ge=1, le=100, description="返回条数"),
    # 查询参数 agent_type：按 Agent 类型过滤，可选
    agent_type: Optional[str] = Query(None, description="agent 类型"),
    # 查询参数 status：按状态过滤，可选（success / failed / running）
    status: Optional[str] = Query(None, description="状态: success / failed / running"),
):
    """最近执行记录列表"""  # 接口文档说明

    # 使用同步数据库会话
    with get_sync_db_session() as session:
        # 构造基础查询：按开始时间倒序排列
        query = session.query(AgentExecution).order_by(
            AgentExecution.start_time.desc()  # 最新的排在最前面
        )
        # 如果指定了 agent_type 过滤条件，追加到查询
        if agent_type:
            query = query.filter(AgentExecution.agent_type == agent_type)
        # 如果指定了 status 过滤条件，追加到查询
        if status:
            query = query.filter(AgentExecution.status == status)

        # 执行查询，限制返回条数
        records = query.limit(limit).all()

        # 将 ORM 对象转换为字典列表返回
        return resp_200([
            {
                "execution_id": r.id,        # 执行记录 ID
                "flow_id": r.flow_id,        # 工作流 ID
                "agent_type": r.agent_type,  # Agent 类型
                "status": r.status,          # 执行状态
                "total_duration": r.total_duration,  # 总耗时（秒）
                "total_tokens": r.total_tokens,      # 总 Token 消耗
                "llm_call_count": r.llm_call_count,  # LLM 调用次数
                "tool_call_count": r.tool_call_count,# 工具调用次数
                "model_name": r.model_name,          # 模型名称
                "error_message": r.error_message,    # 错误信息（成功时为 None）
                # 开始时间，格式化为 ISO 8601 字符串
                "start_time": r.start_time.isoformat() if r.start_time else None,
            }
            for r in records  # 对每条查询结果生成一个字典
        ])
