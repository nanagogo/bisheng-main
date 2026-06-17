"""
验证 AgentMonitorCallback 逻辑正确性（独立运行，不依赖项目包）
模拟 LangChain callback 事件流，检测数据采集是否正确
"""
import time
import uuid
from typing import Any, Dict, List, Optional, Union


class MockLLMResult:
    def __init__(self, token_usage):
        self.llm_output = {"token_usage": token_usage}
        self.generations = []


class MockAgentFinish:
    def __init__(self, log, return_values=None):
        self.log = log
        self.return_values = return_values or {}


class MockRunId:
    def __init__(self):
        self.hex = uuid.uuid4().hex


# ── 从 monitor_callback.py 复制的核心逻辑 ──
class AgentMonitorCallback:
    """采集 Agent 运行时指标：耗时、token、调用次数"""

    def __init__(self, flow_id, chat_id, agent_type="assistant", model_name="", user_id=None):
        self.flow_id = flow_id
        self.chat_id = chat_id
        self.agent_type = agent_type
        self.model_name = model_name
        self.user_id = user_id

        self.start_time = time.time()
        self.llm_start_time = None
        self.tool_start_times = {}

        self.llm_call_count = 0
        self.tool_call_count = 0
        self.prompt_tokens = 0
        self.completion_tokens = 0
        self.total_tokens = 0
        self.llm_duration = 0.0
        self.tool_duration = 0.0
        self.status = "running"
        self.error_message = None
        self.tool_calls_detail = []

    def on_llm_start(self, serialized, prompts, **kwargs):
        self.llm_start_time = time.time()
        self.llm_call_count += 1

    def on_llm_end(self, response, **kwargs):
        if self.llm_start_time:
            self.llm_duration += time.time() - self.llm_start_time
            self.llm_start_time = None
        usage = (response.llm_output or {}).get("token_usage") or {}
        self.prompt_tokens += usage.get("prompt_tokens", 0)
        self.completion_tokens += usage.get("completion_tokens", 0)
        self.total_tokens += usage.get("total_tokens", 0)

    def on_llm_error(self, error, **kwargs):
        if self.llm_start_time:
            self.llm_duration += time.time() - self.llm_start_time
            self.llm_start_time = None

    def on_tool_start(self, serialized, input_str, **kwargs):
        run_id = kwargs.get("run_id")
        if run_id:
            self.tool_start_times[run_id.hex] = time.time()
        self.tool_call_count += 1

    def on_tool_end(self, output, **kwargs):
        run_id = kwargs.get("run_id")
        name = kwargs.get("name", "unknown")
        if run_id and run_id.hex in self.tool_start_times:
            elapsed = time.time() - self.tool_start_times.pop(run_id.hex)
            self.tool_duration += elapsed
            self.tool_calls_detail.append({
                "name": name, "duration": round(elapsed, 3), "status": "success"
            })

    def on_tool_error(self, error, **kwargs):
        run_id = kwargs.get("run_id")
        name = kwargs.get("name", "unknown")
        if run_id and run_id.hex in self.tool_start_times:
            elapsed = time.time() - self.tool_start_times.pop(run_id.hex)
            self.tool_duration += elapsed
            self.tool_calls_detail.append({
                "name": name, "duration": round(elapsed, 3),
                "status": "error", "error": str(error)[:200],
            })

    def on_agent_action(self, action, **kwargs):
        pass

    def on_agent_finish(self, finish, **kwargs):
        self.status = "success"
        self._on_complete()

    def on_chain_error(self, error, **kwargs):
        self.status = "failed"
        self.error_message = str(error)[:500]
        self._on_complete()

    def get_summary(self):
        return {
            "flow_id": self.flow_id,
            "chat_id": self.chat_id,
            "agent_type": self.agent_type,
            "status": self.status,
            "total_duration": round(time.time() - self.start_time, 3),
            "llm_duration": round(self.llm_duration, 3),
            "tool_duration": round(self.tool_duration, 3),
            "llm_call_count": self.llm_call_count,
            "tool_call_count": self.tool_call_count,
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "total_tokens": self.total_tokens,
            "model_name": self.model_name,
            "error_message": self.error_message,
            "tool_calls_detail": self.tool_calls_detail,
        }

    def _on_complete(self):
        """模拟落库（此处只打印）"""
        pass


def test():
    passed = 0
    failed = 0

    def check(name, condition, detail=""):
        nonlocal passed, failed
        if condition:
            passed += 1
            print(f"  [PASS] {name}")
        else:
            failed += 1
            print(f"  [FAIL] {name} -- {detail}")

    # ===== 测试 1：创建 callback =====
    print("\n测试 1: 创建 AgentMonitorCallback")
    cb = AgentMonitorCallback(
        flow_id="flow-001", chat_id="chat-001",
        agent_type="assistant", model_name="gpt-4-test", user_id=1
    )
    check("flow_id 正确", cb.flow_id == "flow-001")
    check("chat_id 正确", cb.chat_id == "chat-001")
    check("agent_type 正确", cb.agent_type == "assistant")
    check("初始状态为 running", cb.status == "running")
    check("初始计数为 0", cb.llm_call_count == 0 and cb.tool_call_count == 0)

    # ===== 测试 2：LLM 调用采集 =====
    print("\n测试 2: LLM 调用采集")
    cb.on_llm_start({"name": "gpt-4"}, ["prompt 1"])
    time.sleep(0.05)
    cb.on_llm_end(
        MockLLMResult({"prompt_tokens": 150, "completion_tokens": 80, "total_tokens": 230}),
        run_id=MockRunId(),
    )

    cb.on_llm_start({"name": "gpt-4"}, ["prompt 2"])
    time.sleep(0.03)
    cb.on_llm_end(
        MockLLMResult({"prompt_tokens": 200, "completion_tokens": 100, "total_tokens": 300}),
        run_id=MockRunId(),
    )

    check("llm_call_count=2", cb.llm_call_count == 2, f"实际: {cb.llm_call_count}")
    check("prompt_tokens=350", cb.prompt_tokens == 350, f"实际: {cb.prompt_tokens}")
    check("completion_tokens=180", cb.completion_tokens == 180, f"实际: {cb.completion_tokens}")
    check("total_tokens=530", cb.total_tokens == 530, f"实际: {cb.total_tokens}")
    check("llm_duration>0.07s", cb.llm_duration > 0.07, f"实际: {cb.llm_duration:.3f}s")

    # ===== 测试 3：Tool 调用采集 =====
    print("\n测试 3: Tool 调用采集")
    rid1 = MockRunId()
    cb.on_tool_start({"name": "web_search"}, '{"query": "test"}', run_id=rid1)
    time.sleep(0.04)
    cb.on_tool_end('{"results": ["r1", "r2"]}', name="web_search", run_id=rid1)

    rid2 = MockRunId()
    cb.on_tool_start({"name": "calculator"}, '{"expression": "1+1"}', run_id=rid2)
    time.sleep(0.02)
    cb.on_tool_end("2", name="calculator", run_id=rid2)

    check("tool_call_count=2", cb.tool_call_count == 2, f"实际: {cb.tool_call_count}")
    check("tool_calls_detail 有 2 条", len(cb.tool_calls_detail) == 2)
    check("第一条 tool 名称正确", cb.tool_calls_detail[0]["name"] == "web_search")
    check("第一条 tool 状态成功", cb.tool_calls_detail[0]["status"] == "success")
    check("第二条 tool 名称正确", cb.tool_calls_detail[1]["name"] == "calculator")
    check("tool_duration>0.05s", cb.tool_duration > 0.05, f"实际: {cb.tool_duration:.3f}s")

    # ===== 测试 4：Agent 完成 =====
    print("\n测试 4: Agent 完成事件")
    cb.on_agent_finish(MockAgentFinish("Agent completed"), run_id=MockRunId())
    check("状态变更为 success", cb.status == "success")

    # ===== 测试 5：get_summary() =====
    print("\n测试 5: get_summary() 汇总")
    s = cb.get_summary()
    check("flow_id 正确", s["flow_id"] == "flow-001")
    check("status=success", s["status"] == "success")
    check("agent_type 正确", s["agent_type"] == "assistant")
    check("llm_call_count=2", s["llm_call_count"] == 2)
    check("tool_call_count=2", s["tool_call_count"] == 2)
    check("total_tokens=530", s["total_tokens"] == 530)
    check("model_name 正确", s["model_name"] == "gpt-4-test")
    check("total_duration>0.1s", s["total_duration"] > 0.1, f"实际: {s['total_duration']}")
    check("无错误信息", s["error_message"] is None)

    # ===== 测试 6：错误场景 =====
    print("\n测试 6: 错误场景采集")
    cb_err = AgentMonitorCallback(flow_id="f-err", chat_id="c-err", agent_type="assistant")
    cb_err.on_chain_error(Exception("LLM 调用超时"), run_id=MockRunId())
    check("状态变更为 failed", cb_err.status == "failed")
    check("错误信息包含 LLM 调用超时", "LLM 调用超时" in cb_err.error_message)

    # ===== 测试 7：LLM error 不会卡住计时 =====
    print("\n测试 7: LLM error 场景")
    cb2 = AgentMonitorCallback(flow_id="f-2", chat_id="c-2")
    cb2.on_llm_start({"name": "gpt-4"}, ["test"])
    time.sleep(0.02)
    cb2.on_llm_error(Exception("timeout"), run_id=MockRunId())
    check("llm_error 后 llm_call_count=1", cb2.llm_call_count == 1)
    check("llm_error 后耗时被记录", cb2.llm_duration > 0.01, f"实际: {cb2.llm_duration:.3f}")

    # ===== 测试 8：空 token_usage 不崩溃 =====
    print("\n测试 8: 容错 — 空 token_usage")
    cb3 = AgentMonitorCallback(flow_id="f-3", chat_id="c-3")
    cb3.on_llm_start({"name": "gpt-4"}, ["test"])
    cb3.on_llm_end(MockLLMResult(None), run_id=MockRunId())  # token_usage is None
    check("空 token 不抛异常", cb3.total_tokens == 0, f"实际: {cb3.total_tokens}")

    # ===== 测试 9：_merge_monitor_callback 逻辑 =====
    print("\n测试 9: _merge_monitor_callback 合并逻辑")
    def mock_merge(callback):
        monitor = AgentMonitorCallback(flow_id="test", chat_id="test", agent_type="assistant")
        return (list(callback) if callback else []) + [monitor]

    # 传入 None
    result = mock_merge(None)
    check("callback=None 时返回 1 个元素", len(result) == 1, f"实际: {len(result)}")
    check("返回元素是 AgentMonitorCallback", isinstance(result[0], AgentMonitorCallback))

    # 传入已有 callback 列表
    existing = ["existing_handler"]
    result = mock_merge(existing)
    check("传入已有 callback 时返回 2 个元素", len(result) == 2, f"实际: {len(result)}")
    check("原有 callback 保留", result[0] == "existing_handler")
    check("追加了 AgentMonitorCallback", isinstance(result[1], AgentMonitorCallback))

    # ===== 结果汇总 =====
    total = passed + failed
    print(f"\n{'='*50}")
    print(f"结果: {passed}/{total} 通过, {failed}/{total} 失败")
    print(f"{'='*50}")
    return failed == 0


if __name__ == "__main__":
    success = test()
    exit(0 if success else 1)
