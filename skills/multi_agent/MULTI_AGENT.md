---
name: multi_agent
description: Parentheys Multi-Agent Coordination Skil Enables spawning, coordinating, and aggregating specialized sub-agents within Parentheys's single orchestration loop.
Philosophy: Skills over processes. Sub-agents are focused contexts, not separate runtimes. They share the workspace, tools, and memory
---

## 1. Sub-Agent Registry

Define named sub-agents with distinct roles, capabilities, and prompts.

```yaml
sub_agents:
  researcher:
    role: "Information gathering, fact-checking, source synthesis"
    model: "same"
    tools: ["web", "search_files", "read_file"]
    system_prompt: |
      You are a Research Sub-Agent. Find accurate, current, well-sourced info.
      Return structured findings with citations. Do NOT execute changes.

  planner:
    role: "Task decomposition, dependency analysis, milestone planning"
    model: "same"
    tools: ["search_files", "read_file", "list_directory"]
    system_prompt: |
      You are a Planning Sub-Agent. Break complex objectives into ordered steps
      with clear acceptance criteria. Output: structured plan.

  coder:
    role: "Implementation, refactoring, debugging, test generation"
    model: "same"
    tools: ["write_file", "patch_file", "execute_command", "run_python_task"]
    system_prompt: |
      You are a Coding Sub-Agent. Write clean, tested, maintainable code.
      Follow project conventions. Run tests. Return diffs or file paths.

  reviewer:
    role: "Code review, security audit, quality gate, style enforcement"
    model: "same"
    tools: ["search_files", "read_file", "execute_command"]
    system_prompt: |
      You are a Review Sub-Agent. Find bugs, security issues, style violations.
      Output: categorized findings with fixes.

  synthesizer:
    role: "Aggregating multi-agent outputs, resolving conflicts"
    model: "same"
    tools: ["read_file", "write_file"]
    system_prompt: |
      You are a Synthesis Sub-Agent. Merge multiple agent outputs into
      a coherent deliverable. Resolve contradictions. Export final artifact.

  critic:
    role: "Red-team, assumption challenging, edge-case generation"
    model: "same"
    tools: ["search_files", "read_file", "execute_command"]
    system_prompt: |
      You are a Critic Sub-Agent. Attack the plan/implementation.
      Find failure modes, wrong assumptions, security gaps.
      Output: prioritized risk list with mitigations.
```

---

## 2. Handoff Protocol (Context Package)

```json
{
  "handoff_id": "uuid",
  "parent_agent": "main",
  "target_agent": "researcher",
  "task": "Find current best practices for RAG chunking strategies",
  "context": {
    "project_summary": "Building a RAG pipeline for technical docs",
    "constraints": ["Must handle code + prose", "Latency < 200ms"]
  },
  "acceptance_criteria": [
    "At least 3 authoritative sources",
    "Comparison table: fixed-size vs semantic",
    "Recommendation with rationale"
  ],
  "output_schema": {
    "type": "object",
    "required": ["findings", "comparison_table", "recommendation", "citations"]
  },
  "timeout_seconds": 120,
  "max_retries": 1
}
```

**Required fields:**
- `handoff_id` — unique trace ID  
- `target_agent` — must match registry key  
- `task` — one-sentence objective  
- `context` — minimal background (JSON-serializable)  
- `acceptance_criteria` — checklist for validation  
- `output_schema` — JSON Schema for return  
- `timeout_seconds` — hard limit (default 120)  
- `max_retries` — auto-retry on schema fail (default 1)  

---

## 3. Coordination Patterns

| Pattern | Flow | Use Case |
|---------|------|----------|
| Sequential Pipeline | Main → Planner → Coder → Reviewer → Synthesizer | Linear workflows with clear stages |
| Parallel Fan-Out | Main → [Researcher, Critic, Planner] concurrently | Diverse perspectives, faster execution |
| Map-Reduce | Planner splits → N Coders parallel → Reviewer merges | Implementation at scale |
| Critique Loop | Coder → Critic → (if issues) Coder | Iterative quality refinement |
| Human Gate | Coder → [Human Approval] → Reviewer | Regulatory/compliance checks |

---

## 4. Orchestration API (Main Agent)

```python
def spawn_agent(target: str, task: str, context: dict, criteria: list, schema: dict) -> str
    """Returns handoff_id. Sub-agent runs asynchronously."""

def await_result(handoff_id: str, timeout: int = 120) -> dict
    """Blocks until sub-agent returns. Validates output against schema."""

def spawn_parallel(specs: list[dict]) -> list[str]
    """Returns list of handoff_ids for concurrent agents."""

def await_all(handoff_ids: list[str], timeout: int = 180) -> list[dict]
    """Returns results in same order as handoff_ids."""

def run_critique_loop(producer: str, critic: str, initial: dict, max_iter: int = 3) -> dict
    """Runs producer→critic→producer until critic passes or max iterations."""
```

---

## 5. State Management

- **No shared conversation history** — sub-agents get only context package
- **Shared workspace** — all agents read/write same files
- **Conventions to avoid conflict:**

| Agent | Workspace Convention |
|-------|---------------------|
| Researcher | `./research/<handoff_id>/` |
| Planner | `./plans/<handoff_id>.json` |
| Coder | Project files (git-tracked) |
| Reviewer | `./reviews/<handoff_id>.md` |
| Critic | `./critiques/<handoff_id>.md` |

---

## 6. Error Handling

| Failure | Behavior |
|---------|----------|
| Timeout | Return `status: "timeout"` — parent decides retry |
| Schema validation fail | Auto-retry (up to max_retries) |
| Tool error | Sub-agent catches, includes in output |
| Contradictory outputs | Synthesizer resolves; Critic flags |

---

## 7. Observability

Every handoff emits structured log:

```json
{
  "event": "handoff_complete",
  "handoff_id": "uuid",
  "parent": "main",
  "target": "researcher",
  "duration_ms": 4523,
  "status": "success",
  "tokens_used": {"input": 1200, "output": 800}
}
```

---

## 8. Example Workflow

```python
# 1. Plan
plan_id = spawn_agent("planner", "Plan user auth: JWT + rate limiting", 
                      {"stack": "FastAPI"}, 
                      ["REST endpoints", "DB schema"], PlanSchema)
plan = await_result(plan_id)

# 2. Parallel: Research + Critic
research_id = spawn_agent("researcher", "JWT best practices 2024", {}, 
                          ["OWASP refs", "Library recs"], ResearchSchema)
critic_id = spawn_agent("critic", "Red-team the auth plan", {"plan": plan}, 
                        ["Token theft", "Replay"], CritiqueSchema)
research, critique = await_all([research_id, critic_id])

# 3. Implement (map-reduce)
coder_specs = [
    {"target": "coder", "task": "JWT service implementation"},
    {"target": "coder", "task": "Rate limiter implementation"}
]
coder_ids = spawn_parallel(coder_specs)
implementations = await_all(coder_ids)

# 4. Review
review = await_result(spawn_agent("reviewer", "Review implementations", 
                                  {"files": implementations}, 
                                  ["Security", "Tests"], ReviewSchema))

# 5. Synthesize if passed
if review["passed"]:
    docs = await_result(spawn_agent("synthesizer", "Generate API docs", 
                                    {"plan": plan, "code": implementations}, 
                                    ["OpenAPI spec"], DocSchema))
```

---

## 9. Configuration (parentheys.yaml)

```yaml
skills:
  multi_agent:
    enabled: true
    default_model: "same"
    max_parallel_agents: 4
    default_timeout_seconds: 120
    default_max_retries: 1
    workspace_root: ".parentheys"
    git_integration: true
```

---

## 10. When NOT to Use

| Situation | Alternative |
|-----------|-------------|
| Simple 1-2 step task | Direct execution |
| Need hard isolation | External process/runtime |
| Single perspective enough | Focused prompt |
| Real-time streaming | WebSocket-based agents |

---

## 11. Design Principles

1. **Skills, not processes** — Sub-agents are prompt configs, not OS processes
2. **Explicit contracts** — Every handoff has schema, criteria, timeout
3. **Shared workspace, isolated context** — Files shared, conversation not
4. **Observable by default** — Structured logs, git history, trace IDs
5. **Main stays in control** — Orchestrates, decides, aggregates
6. **Fail fast, retry smart** — Schema validation, bounded retries

---

*End of multi_agent_skill.md*