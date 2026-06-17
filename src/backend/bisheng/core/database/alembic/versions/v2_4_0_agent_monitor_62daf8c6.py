# 数据库迁移文件：创建 agent_execution 表用于 Agent 运行时监控
# 通过 alembic upgrade head 命令执行，或随应用启动时自动创建
"""
Add agent_execution table for agent runtime monitoring.

Revision ID: 62daf8c60925451f  # 迁移版本号，唯一标识本次迁移
Revises: 9ba42685e830           # 基于的上一个迁移版本 ID
Create Date: 2026-06-17         # 创建日期
"""
# 导入类型提示：用于声明 revision 相关的变量类型
from typing import Sequence, Union

# 导入 Alembic 的 op 对象：提供 create_table / drop_table 等数据库操作
from alembic import op
# 导入 SQLAlchemy：用于定义列类型如 String / Integer / Float / DateTime 等
import sqlalchemy as sa


# 当前迁移的唯一版本号，Alembic 用它来追踪迁移历史
revision: str = '62daf8c60925451f'
# 此迁移基于 v2_3_0_beta1 的 9ba42685e830 版本，形成迁移链
down_revision: Union[str, Sequence[str], None] = '9ba42685e830'
# 分支标签（本项目不使用分支迁移，设为 None）
branch_labels: Union[str, Sequence[str], None] = None
# 依赖的其他迁移（本项目无跨数据库依赖）
depends_on: Union[str, Sequence[str], None] = None


# upgrade() 函数：执行正向迁移，创建 agent_execution 表
def upgrade() -> None:
    # 使用 Alembic 的 op.create_table 创建新表
    op.create_table(
        'agent_execution',  # 表名，与 SQLModel 模型中 __tablename__ 一致
        # 主键：执行记录的唯一 ID，字符串类型，长度 64
        sa.Column('id', sa.String(64), primary_key=True),
        # 工作流/技能 ID，建立索引以加速按 flow_id 查询
        sa.Column('flow_id', sa.String(64), index=True),
        # 对话 ID，建立索引以加速按 chat_id 查询
        sa.Column('chat_id', sa.String(64), index=True),
        # Agent 类型：assistant / linsight / autogen
        sa.Column('agent_type', sa.String(32)),
        # 执行状态：running / success / failed
        sa.Column('status', sa.String(16)),
        # Agent 开始执行的时间
        sa.Column('start_time', sa.DateTime),
        # Agent 执行结束的时间，运行中时为 NULL
        sa.Column('end_time', sa.DateTime, nullable=True),
        # 总耗时（秒），默认 0.0
        sa.Column('total_duration', sa.Float, default=0.0),
        # LLM 调用累计耗时（秒）
        sa.Column('llm_duration', sa.Float, default=0.0),
        # 工具调用累计耗时（秒）
        sa.Column('tool_duration', sa.Float, default=0.0),
        # 累计输入 Token 数量
        sa.Column('prompt_tokens', sa.Integer, default=0),
        # 累计输出 Token 数量
        sa.Column('completion_tokens', sa.Integer, default=0),
        # 累计总 Token 数量
        sa.Column('total_tokens', sa.Integer, default=0),
        # LLM 调用次数
        sa.Column('llm_call_count', sa.Integer, default=0),
        # 工具调用次数
        sa.Column('tool_call_count', sa.Integer, default=0),
        # 工具调用明细列表（JSON 格式），允许为空
        sa.Column('tool_calls_detail', sa.JSON, nullable=True),
        # 错误信息，执行失败时写入，允许为空
        sa.Column('error_message', sa.Text, nullable=True),
        # 使用的模型名称，如 gpt-4 / qwen3 等
        sa.Column('model_name', sa.String(128), nullable=True),
        # 扩展字段（JSON 格式），预留用于未来追加监控信息
        sa.Column('extra', sa.JSON, nullable=True),
    )


# downgrade() 函数：执行回滚迁移，删除 agent_execution 表
def downgrade() -> None:
    # 删除 agent_execution 表（回滚时使用，如 alembic downgrade -1）
    op.drop_table('agent_execution')
