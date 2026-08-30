"""
examples/langchain_demo.py
--------------------------
AgentOS + LangChain integration demo.

Runs THREE scenarios back-to-back without needing any API keys.
Uses a deterministic FakeLLM that always loops on the same tool call,
so you can see exactly what the guard does in each mode.

Run:
    pip install langchain langchain-core
    python examples/langchain_demo.py

To use with a real LLM (OpenAI, Gemini, etc.) see the bottom of this file.
"""

import sys, os, time

# ── Install guard ─────────────────────────────────────────────────────────────
# Gives a clear error instead of a confusing ImportError deep in the stack.
_MISSING = []
for _pkg in ("langchain", "langchain_core"):
    try:
        __import__(_pkg)
    except ImportError:
        _MISSING.append(_pkg)

if _MISSING:
    print("\n  ✕  Missing dependencies for langchain_demo.py\n")
    print("  Install with:\n")
    print("    pip install langchain langchain-core langchain-community\n")
    print("  Or using the extras:\n")
    print("    pip install -e '.[langchain]'\n")
    sys.exit(1)
# ─────────────────────────────────────────────────────────────────────────────

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from langchain.agents import AgentType, initialize_agent
from langchain.tools import tool
from langchain_core.language_models.fake import FakeListLLM

from agentos.integrations.langchain import AgentOSCallbackHandler

# ──────────────────────────────────────────────────────────
#  Fake tools — simulate a real agent calling web APIs
# ──────────────────────────────────────────────────────────

@tool
def search_web(query: str) -> str:
    """Search the web for a query and return a snippet."""
    time.sleep(0.05)   # simulate network latency
    return f"Results for '{query}': [snippet 1] [snippet 2]"


@tool
def summarise_page(url: str) -> str:
    """Fetch a URL and return a one-paragraph summary."""
    time.sleep(0.05)
    return f"Summary of {url}: This page discusses ..."


@tool
def write_report(topic: str) -> str:
    """Write a final report on a topic based on prior research."""
    return f"# Report on {topic}\n\nBased on research: ..."


tools = [search_web, summarise_page, write_report]

# ──────────────────────────────────────────────────────────
#  FakeLLM responses — simulates a looping buggy agent
#  (calls search_web with the same query over and over)
# ──────────────────────────────────────────────────────────
LOOP_RESPONSES = [
    # Turn 1 — decide to search
    (
        "Thought: I need to research AgentOS.\n"
        "Action: search_web\n"
        'Action Input: {"query": "AgentOS runtime governor"}'
    ),
    # Turn 2 — same search (loop bug)
    (
        "Thought: Let me search again to make sure.\n"
        "Action: search_web\n"
        'Action Input: {"query": "AgentOS runtime governor"}'
    ),
    # Turn 3 — same search again
    (
        "Thought: One more search just in case.\n"
        "Action: search_web\n"
        'Action Input: {"query": "AgentOS runtime governor"}'
    ),
    # Turn 4 — same search (this is the 4th identical call → loop kill)
    (
        "Thought: Let me triple-check.\n"
        "Action: search_web\n"
        'Action Input: {"query": "AgentOS runtime governor"}'
    ),
    # Turn 5 — if somehow not killed, finishes
    "Thought: I now know the answer.\nFinal Answer: AgentOS guards agents at runtime.",
]

BUDGET_RESPONSES = [
    # Calls write_report (expensive) multiple times until budget cap fires
    (
        "Thought: Let me write a report.\n"
        "Action: write_report\n"
        'Action Input: {"topic": "AI governance"}'
    ),
] * 8 + ["Thought: Done.\nFinal Answer: Done."]

HEALTHY_RESPONSES = [
    (
        "Thought: I'll search, then summarise, then report.\n"
        "Action: search_web\n"
        'Action Input: {"query": "AI safety"}'
    ),
    (
        "Thought: Good, now summarise.\n"
        "Action: summarise_page\n"
        'Action Input: {"url": "https://example.com/ai-safety"}'
    ),
    (
        "Thought: Now write the report.\n"
        "Action: write_report\n"
        'Action Input: {"topic": "AI safety"}'
    ),
    "Thought: Done.\nFinal Answer: Research complete.",
]

DIVIDER = "\n" + "=" * 60 + "\n"


def run_scenario(title, llm_responses, handler_kwargs, task):
    """Run one scenario and print results. Catches AgentKilled gracefully."""
    print(DIVIDER)
    print(f"  SCENARIO: {title}")
    print(DIVIDER)

    llm = FakeListLLM(responses=llm_responses)
    handler = AgentOSCallbackHandler(**handler_kwargs)

    agent = initialize_agent(
        tools=tools,
        llm=llm,
        agent=AgentType.ZERO_SHOT_REACT_DESCRIPTION,
        callbacks=[handler],
        handle_parsing_errors=True,
        verbose=False,
        max_iterations=10,
    )

    try:
        result = agent.run(task)
        print(f"  Agent result: {result!r}")
    except Exception as exc:
        # In enforce mode, AgentKilled bubbles up as the run error
        print(f"  Run stopped by guard: {type(exc).__name__}: {exc}")

    print(f"\n  Summary → ${handler.total_usd:.4f} spent · {handler.call_count} tool calls · killed={handler.was_killed}")


# ──────────────────────────────────────────────────────────────────────────────
#  Scenario 1: Healthy agent — completes normally under budget + loop limit
# ──────────────────────────────────────────────────────────────────────────────
run_scenario(
    title="1. Healthy agent — completes under budget + loop threshold",
    llm_responses=HEALTHY_RESPONSES,
    handler_kwargs={
        "agent_id": "healthy_agent",
        "budget_usd": 5.0,
        "loop_threshold": 4,
        "shadow": True,           # shadow is the default — showing it explicitly
        "cost_per_call": 0.10,
    },
    task="Research AI safety and write a short report.",
)

# ──────────────────────────────────────────────────────────────────────────────
#  Scenario 2: Loop bug — Shadow mode (detects, warns, does NOT stop the agent)
# ──────────────────────────────────────────────────────────────────────────────
run_scenario(
    title="2. Loop bug — Shadow mode (detect only, agent keeps running)",
    llm_responses=LOOP_RESPONSES,
    handler_kwargs={
        "agent_id": "looping_agent_shadow",
        "budget_usd": 5.0,
        "loop_threshold": 3,
        "shadow": True,           # 👻 SHADOW — no hard kill
        "cost_per_call": 0.001,
    },
    task="Research AgentOS.",
)

# ──────────────────────────────────────────────────────────────────────────────
#  Scenario 3: Loop bug — Enforce mode (kills the agent immediately)
# ──────────────────────────────────────────────────────────────────────────────
run_scenario(
    title="3. Loop bug — Enforce mode (hard kill at threshold)",
    llm_responses=LOOP_RESPONSES,
    handler_kwargs={
        "agent_id": "looping_agent_enforce",
        "budget_usd": 5.0,
        "loop_threshold": 3,
        "shadow": False,          # 🛑 ENFORCE — raises AgentKilled
        "cost_per_call": 0.001,
    },
    task="Research AgentOS.",
)

print(DIVIDER)
print("  All scenarios complete. Check the dashboard:")
print("  http://localhost:3000")
print(DIVIDER)


# ──────────────────────────────────────────────────────────────────────────────
#  Swap in a real LLM (uncomment one block below, set your API key)
# ──────────────────────────────────────────────────────────────────────────────
#
# --- OpenAI ---
# from langchain_openai import ChatOpenAI
# llm = ChatOpenAI(model="gpt-4o-mini", temperature=0)
#
# --- Google Gemini ---
# from langchain_google_genai import ChatGoogleGenerativeAI
# llm = ChatGoogleGenerativeAI(model="gemini-2.0-flash")
#
# --- Then create your agent: ---
# from langchain_community.tools import WikipediaQueryRun
# from langchain_community.utilities import WikipediaAPIWrapper
#
# real_tools = [WikipediaQueryRun(api_wrapper=WikipediaAPIWrapper())]
# handler = AgentOSCallbackHandler(
#     agent_id="real_agent",
#     budget_usd=1.00,                      # tight cap for testing
#     cost_table={"WikipediaQueryRun": 0.002, "*": 0.001},
# )
# agent = initialize_agent(real_tools, llm, callbacks=[handler],
#                          agent=AgentType.ZERO_SHOT_REACT_DESCRIPTION)
# print(agent.run("What is the history of AI safety research?"))
