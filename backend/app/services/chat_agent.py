import json
import logging
import os
import re
from typing import Any, Dict, List, Optional
import urllib.request
from app.services.llm_client import get_client, parse_llm_json
from app.services.ai_guardrails import (
    CHAT_SYSTEM_PROMPT,
    ONBOARDING_SYSTEM_PROMPT,
    check_query_guardrail,
    derive_follow_ups,
    sanitize_agent_actions,
    sanitize_reply_markdown,
)

logger = logging.getLogger("levelup.chat_agent")

AGENT_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "create_task",
            "description": "Create a new task on the user's Kanban board",
            "parameters": {
                "type": "object",
                "properties": {
                    "title": {"type": "string", "description": "Task title"},
                    "priority": {"type": "string", "enum": ["HIGH", "MEDIUM", "LOW"], "description": "Task priority"},
                    "status": {"type": "string", "enum": ["NOT_STARTED", "IN_PROGRESS", "COMPLETED"], "description": "Initial status"},
                    "deadline": {"type": "string", "description": "Deadline in YYYY-MM-DDTHH:MM:SS format, or null"},
                    "estimated_minutes": {"type": "integer", "minimum": 5, "maximum": 1440, "description": "Estimated study duration (ETD) in minutes, e.g. 60 or 90"},
                    "notes": {"type": "string", "description": "Optional notes"},
                },
                "required": ["title"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "update_task_status",
            "description": "Move a task to a different status column (To Do, In Progress, Completed)",
            "parameters": {
                "type": "object",
                "properties": {
                    "task_title": {"type": "string", "description": "Title of the task to update"},
                    "status": {"type": "string", "enum": ["NOT_STARTED", "IN_PROGRESS", "COMPLETED"]},
                },
                "required": ["task_title", "status"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "update_task_priority",
            "description": "Change a task's priority level",
            "parameters": {
                "type": "object",
                "properties": {
                    "task_title": {"type": "string", "description": "Title of the task to update"},
                    "priority": {"type": "string", "enum": ["HIGH", "MEDIUM", "LOW"]},
                },
                "required": ["task_title", "priority"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "delete_task",
            "description": "Delete a task from the board",
            "parameters": {
                "type": "object",
                "properties": {
                    "task_title": {"type": "string", "description": "Title of the task to delete"},
                },
                "required": ["task_title"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_skill",
            "description": "Add a new skill to the user's portfolio",
            "parameters": {
                "type": "object",
                "properties": {
                    "title": {"type": "string", "description": "Skill name"},
                    "category_name": {"type": "string", "description": "Category to file the skill under"},
                    "priority": {"type": "string", "enum": ["HIGH", "MEDIUM", "LOW"]},
                },
                "required": ["title"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "update_skill_progress",
            "description": "Update a skill's progress percentage",
            "parameters": {
                "type": "object",
                "properties": {
                    "skill_name": {"type": "string", "description": "Name of the skill"},
                    "progress": {"type": "integer", "minimum": 0, "maximum": 100, "description": "New progress value"},
                },
                "required": ["skill_name", "progress"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "update_skill_subskills",
            "description": "Add subskills or mark subskills completed under an existing skill",
            "parameters": {
                "type": "object",
                "properties": {
                    "skill_name": {"type": "string", "description": "Name of an existing tracked skill"},
                    "add_items": {"type": "array", "items": {"type": "string"}, "description": "New subskill titles to add"},
                    "complete_items": {"type": "array", "items": {"type": "string"}, "description": "Existing subskill titles to mark completed"},
                },
                "required": ["skill_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_goal",
            "description": "Create a career or learning goal for the learner",
            "parameters": {
                "type": "object",
                "properties": {
                    "title": {"type": "string", "description": "Goal title, e.g. Backend Python Engineer"},
                    "target_role": {"type": "string", "description": "Target role name"},
                    "deadline": {"type": "string", "description": "Optional YYYY-MM-DD target date"},
                },
                "required": ["title"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_or_update_vault_note",
            "description": "Create or update a Markdown note in the user's Cloud Vault",
            "parameters": {
                "type": "object",
                "properties": {
                    "file_path": {"type": "string", "description": "Vault path ending in .md, e.g. Algo/BinarySearch.md"},
                    "content": {"type": "string", "description": "Full Markdown note content"},
                },
                "required": ["file_path", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_vault_note",
            "description": "Read the full Markdown content of a Cloud Vault note by path or title (read-only)",
            "parameters": {
                "type": "object",
                "properties": {
                    "file_path_or_title": {"type": "string", "description": "Exact file_path (e.g. Algo/DP.md) or note title"},
                },
                "required": ["file_path_or_title"],
            },
        },
    },
]

READ_ONLY_TOOLS = {"read_vault_note"}

# Maps tool call names to the action format the frontend already understands
def _tool_call_to_action(name: str, args: Dict[str, Any]) -> Dict[str, Any]:
    if name == "create_task":
        return {
            "type": "CREATE_TASK",
            "data": {
                "title": args.get("title", ""),
                "priority": args.get("priority", "MEDIUM"),
                "status": args.get("status", "NOT_STARTED"),
                "deadline": args.get("deadline"),
                "estimated_minutes": args.get("estimated_minutes"),
                "notes": args.get("notes", ""),
            },
        }
    if name == "update_task_status":
        return {
            "type": "UPDATE_TASK_STATUS",
            "data": {
                "taskTitle": args.get("task_title", ""),
                "status": args.get("status", "IN_PROGRESS"),
            },
        }
    if name == "update_task_priority":
        return {
            "type": "UPDATE_TASK_PRIORITY",
            "data": {
                "taskTitle": args.get("task_title", ""),
                "priority": args.get("priority", "MEDIUM"),
            },
        }
    if name == "delete_task":
        return {
            "type": "DELETE_TASK",
            "data": {"taskTitle": args.get("task_title", "")},
        }
    if name == "create_skill":
        return {
            "type": "CREATE_SKILL",
            "data": {
                "title": args.get("title", ""),
                "categoryName": args.get("category_name", "General"),
                "priority": args.get("priority", "MEDIUM"),
                "progress": 0,
            },
        }
    if name == "update_skill_progress":
        return {
            "type": "UPDATE_SKILL_PROGRESS",
            "data": {
                "skillName": args.get("skill_name", ""),
                "progress": args.get("progress", 0),
            },
        }
    if name == "update_skill_subskills":
        return {
            "type": "UPDATE_SKILL_SUBSKILLS",
            "data": {
                "skillName": args.get("skill_name", ""),
                "addItems": args.get("add_items") or [],
                "completeItems": args.get("complete_items") or [],
            },
        }
    if name == "create_goal":
        return {
            "type": "CREATE_GOAL",
            "data": {
                "title": args.get("title", ""),
                "targetRole": args.get("target_role") or args.get("title", ""),
                "deadline": args.get("deadline") or "",
            },
        }
    if name == "create_or_update_vault_note":
        raw_path = (args.get("file_path") or "Notes/Untitled.md").strip().lstrip("/")
        if not raw_path.lower().endswith(".md"):
            raw_path += ".md"
        return {
            "type": "UPSERT_VAULT_NOTE",
            "data": {
                "filePath": raw_path,
                "content": args.get("content", ""),
            },
        }
    return {"type": name.upper(), "data": args}


def _execute_read_tool(
    name: str,
    args: Dict[str, Any],
    uow: Any = None,
    store: Any = None,
    user_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Execute read-only context inspection tools cleanly inside the agent loop."""
    if name != "read_vault_note":
        return {"error": f"Unknown read tool: {name}"}
    if not uow or not user_id:
        return {"error": "Cloud Vault lookup unavailable in offline mode"}
    query = (args.get("file_path_or_title") or "").strip()
    if not query:
        return {"error": "Missing file_path_or_title"}
    try:
        note = uow.vault.get_by_path(user_id, query.lstrip("/"))
        if not note:
            matches = uow.vault.search(user_id, query, limit=1)
            note = matches[0] if matches else None
        if not note:
            return {"error": f"No note found matching '{query}'"}
        raw = store.get_object(note.s3_key) if store else None
        content = raw.decode("utf-8") if raw is not None else (note.content_excerpt or "")
        return {
            "id": note.id,
            "title": note.title,
            "file_path": note.file_path,
            "content": content[:5000],
        }
    except Exception as exc:
        return {"error": f"Failed to read note: {exc}"}


def _dispatch_tool_calls(
    tool_calls: List[Any],
    llm_messages: List[Dict[str, Any]],
    collected_actions: List[Dict[str, Any]],
    uow: Any = None,
    store: Any = None,
    user_id: Optional[str] = None,
) -> None:
    """Append read tool outputs or queue HITL workspace mutations onto the conversation trace."""
    for tc in tool_calls:
        args = json.loads(tc.function.arguments) if isinstance(tc.function.arguments, str) else tc.function.arguments
        if tc.function.name in READ_ONLY_TOOLS:
            read_res = _execute_read_tool(tc.function.name, args, uow=uow, store=store, user_id=user_id)
            llm_messages.append({
                "role": "tool",
                "tool_call_id": tc.id,
                "content": json.dumps(read_res),
            })
        else:
            action = _tool_call_to_action(tc.function.name, args)
            collected_actions.append(action)
            llm_messages.append({
                "role": "tool",
                "tool_call_id": tc.id,
                "content": json.dumps({"status": "staged_for_user_approval", "action": action["type"], "details": action["data"]}),
            })

def _fetch_github_repo_summary(url: str) -> Optional[str]:
    """Extract owner/repo and fetch public repository metadata."""
    match = re.search(r"github\.com/([^/]+)/([^/]+)", url)
    if not match:
        return None
    owner, repo = match.group(1), match.group(2).replace(".git", "")
    # Validate: only allow github.com API calls (prevent SSRF)
    api_url = f"https://api.github.com/repos/{owner}/{repo}"
    try:
        req = urllib.request.Request(api_url, headers={"User-Agent": "LevelUP-Agent"})
        with urllib.request.urlopen(req, timeout=3) as resp:  # noqa: S310
            data = json.load(resp)  # FIX: decode response before reading fields
            full_name = data.get('full_name', f"{owner}/{repo}")
            desc = data.get('description', 'No description')
            lang = data.get('language', 'N/A')
            topics = ', '.join(data.get('topics', []))
            stars = data.get('stargazers_count', 0)
            return f"GitHub Repo: {full_name}\nDescription: {desc}\nLanguage: {lang}\nTopics: {topics}\nStars: {stars}"
    except Exception:
        return f"GitHub Repository: {owner}/{repo}"



def _smart_fallback_response(query: str, context: Dict[str, Any]) -> Dict[str, Any]:
    q = query.lower()
    tracked_skills = context.get('trackedSkills') or []
    tasks = context.get('tasks') or []
    vault_notes = context.get('vaultNotes') or []
    current_page = context.get('currentPage') or {}
    page_label = current_page.get('label') or current_page.get('name') or ''
    active_roadmap = context.get('activeRoadmap') or {}

    actions = []
    follow_ups = [
        "What should I learn next?",
        "Add a high-priority task for tomorrow",
        "Give me a mock interview question"
    ]

    # 1. Detect Task Creation
    if re.search(r'\b(?:add|create|new|schedule|remind)\b.*\b(?:task|todo|to-do|item)\b', q) or 'add a task' in q or 'create a task' in q:
        title = re.sub(r'^(?:please\s+)?(?:can you\s+)?(?:add|create|new|schedule)\s+(?:a\s+)?(?:(?:high|medium|low)\s+)?(?:priority\s+)?(?:task|todo|to-do)?(?:\s+for\s+me|\s+for|\s+to|\s*:)?\s*', '', query, flags=re.IGNORECASE).strip(' "\':-')
        priority = 'HIGH' if 'high' in q else 'LOW' if 'low' in q else 'MEDIUM'
        status = 'IN_PROGRESS' if any(w in q for w in ['current', 'in progress', 'today', 'now']) else 'NOT_STARTED'

        deadline = None
        if 'tomorrow' in q:
            from datetime import datetime, timedelta
            deadline = (datetime.now() + timedelta(days=1)).strftime('%Y-%m-%dT18:00:00')

        if not title:
            title = "Review learning goals and milestones"

        actions.append({
            'type': 'CREATE_TASK',
            'data': {
                'title': title,
                'priority': priority,
                'status': status,
                'deadline': deadline,
                'notes': f'Created via LevelUP AI Assistant'
            }
        })
        return {
            'reply': f"✅ Added **{title}** to your **{'Current (In Progress)' if status == 'IN_PROGRESS' else 'To Do'}** board with **{priority}** priority!",
            'actions': actions,
            'suggestedFollowUps': [
                "Show my current tasks",
                "Add another task for tomorrow",
                "What skills should I learn next?"
            ]
        }

    # 2. Contextual Page & Vault Summary
    if any(k in q for k in ('summarize', 'summary', 'this page', 'what am i looking at', 'vault', 'my notes')):
        lines = []
        if page_label:
            lines.append(f"📍 **Current View:** {page_label}")
        if active_roadmap.get('title'):
            lines.append(f"🧭 **Active Roadmap:** {active_roadmap['title']}")
        if tracked_skills:
            top_skills = ", ".join(f"{s.get('name')} ({s.get('progress', 0)}%)" for s in tracked_skills[:4] if s.get('name'))
            if top_skills:
                lines.append(f"📚 **Tracked Skills:** {top_skills}")
        if tasks:
            open_tasks = [t for t in tasks if t.get('status') != 'COMPLETED']
            top_tasks = ", ".join(t.get('title', '') for t in open_tasks[:3] if t.get('title'))
            lines.append(f"✅ **Open Tasks ({len(open_tasks)}):** {top_tasks or 'All caught up!'}")
        if vault_notes:
            lines.append("\n🧠 **Grounded Vault Notes:**")
            for note in vault_notes[:4]:
                excerpt = (note.get('excerpt') or '').replace('\n', ' ').strip()[:110]
                lines.append(f"- **{note.get('title') or note.get('file_path')}** (`{note.get('file_path')}`): {excerpt}")

        summary_body = "\n".join(lines) if lines else "Share your active page context using the toggle above so I can ground answers in your current tab and notes."
        return {
            'reply': f"### Workspace Context Snapshot\n{summary_body}",
            'actions': [],
            'suggestedFollowUps': [
                "Create a study task from these notes",
                "Quiz me on my top note",
                "What should I focus on next?"
            ]
        }

    # 3. General Fallback
    skill_names = [s.get('name') for s in tracked_skills[:3] if s.get('name')]
    skills_context = f" I see you're working on **{', '.join(skill_names)}**." if skill_names else ""
    page_note = f" (Viewing **{page_label}**)" if page_label else ""
    return {
        'reply': f"👋 I'm your **LevelUP AI Side Panel**{page_note}.{skills_context}\n\nI can help you:\n- **Summarize & reason over your active page & Cloud Vault notes**\n- **Analyze architecture diagrams and GitHub repos**\n- **Auto-schedule and organize tasks** on your Kanban board\n- **Practice technical interview questions**\n\nWhat would you like to work on right now?",
        'actions': [],
        'suggestedFollowUps': follow_ups
    }


def _build_llm_messages(
    messages: List[Dict[str, Any]],
    context: Dict[str, Any],
    allow_images: bool = True,
) -> List[Dict[str, Any]]:
    context_str = json.dumps(context, indent=2)
    system = f"{CHAT_SYSTEM_PROMPT}\n\n### Current User Context:\n{context_str}\n"
    llm_messages = [{"role": "system", "content": system}]
    for m in messages[-10:]:
        role = m.get("role", "user")
        content = m.get("content", "")
        image = m.get("image")
        if role == "user" and image and allow_images:
            llm_messages.append({
                "role": "user",
                "content": [
                    {"type": "text", "text": content or "Please inspect and analyze this image:"},
                    {"type": "image_url", "image_url": {"url": image}},
                ],
            })
        elif role == "user" and image:
            note = "\n\n[Note: User attached an image, but the active LLM model is text-only. Answer what you can from text and ask them to describe or paste the diagram/code text if needed.]"
            llm_messages.append({"role": "user", "content": (content or "Please help with this diagram.") + note})
        else:
            llm_messages.append({"role": role, "content": content})
    return llm_messages


def _serialize_tool_msg(msg: Any) -> Dict[str, Any]:
    return {
        "role": "assistant",
        "content": getattr(msg, "content", None) or "",
        "tool_calls": [
            {
                "id": tc.id,
                "type": "function",
                "function": {
                    "name": tc.function.name,
                    "arguments": tc.function.arguments if isinstance(tc.function.arguments, str) else json.dumps(tc.function.arguments),
                },
            }
            for tc in (getattr(msg, "tool_calls", None) or [])
        ],
    }


def _select_chat_model(client_info: Dict[str, Any], messages: List[Dict[str, Any]]) -> str:
    has_image = any(m.get("image") for m in messages[-10:])
    if has_image and client_info.get("vision_model"):
        return client_info["vision_model"]
    return client_info["model"]


async def process_chat_message(
    messages: List[Dict[str, Any]],
    context: Optional[Dict[str, Any]] = None,
    uow: Any = None,
    store: Any = None,
    user_id: Optional[str] = None,
) -> Dict[str, Any]:
    context = context or {}
    last_user_query = ""

    for m in reversed(messages):
        if m.get("role") == "user":
            raw = m.get("content", "")
            last_user_query = raw if isinstance(raw, str) else ""
            break

    blocked_reply = check_query_guardrail(last_user_query)
    if blocked_reply:
        return {
            "reply": blocked_reply,
            "actions": [],
            "suggestedFollowUps": derive_follow_ups(context, []),
        }

    client_info = get_client()

    # GitHub URL enrichment
    if "github.com/" in last_user_query:
        import asyncio
        github_info = await asyncio.to_thread(_fetch_github_repo_summary, last_user_query)
        if github_info:
            context["githubInspection"] = github_info

    if client_info is None:
        return _smart_fallback_response(last_user_query, context)

    has_image = any(m.get("image") for m in messages[-10:])
    allow_images = not has_image or bool(client_info.get("vision_model"))
    target_model = _select_chat_model(client_info, messages)
    llm_messages = _build_llm_messages(messages, context, allow_images=allow_images)
    collected_actions: List[Dict[str, Any]] = []

    try:
        # Agent loop — up to 5 iterations of tool calling
        for _iteration in range(5):
            try:
                response = await client_info["client"].chat.completions.create(
                    model=target_model,
                    temperature=0.25,
                    messages=llm_messages,
                    tools=AGENT_TOOLS,
                    tool_choice="auto",
                )
            except Exception:
                # Model may not support tools param — fall back to no-tools call
                response = await client_info["client"].chat.completions.create(
                    model=target_model,
                    temperature=0.25,
                    messages=llm_messages,
                )

            choice = response.choices[0]
            msg = choice.message

            # If the model made tool calls, collect them and feed results back
            if hasattr(msg, "tool_calls") and msg.tool_calls:
                llm_messages.append(_serialize_tool_msg(msg))
                _dispatch_tool_calls(msg.tool_calls, llm_messages, collected_actions, uow=uow, store=store, user_id=user_id)
                continue

            # Text response — we're done
            content = msg.content or ""

            # Try parsing as the old JSON format for backward compat with prompt-based models
            parsed = parse_llm_json(content)
            if isinstance(parsed, dict) and "reply" in parsed:
                old_actions = parsed.get("actions", [])
                if isinstance(old_actions, list):
                    collected_actions.extend(old_actions)
                safe_actions = sanitize_agent_actions(last_user_query, collected_actions)
                return {
                    "reply": sanitize_reply_markdown(parsed["reply"]),
                    "actions": safe_actions,
                    "suggestedFollowUps": parsed.get("suggestedFollowUps") or derive_follow_ups(context, safe_actions),
                }

            safe_actions = sanitize_agent_actions(last_user_query, collected_actions)
            return {
                "reply": sanitize_reply_markdown(content) or "Here is what I found for you.",
                "actions": safe_actions,
                "suggestedFollowUps": derive_follow_ups(context, safe_actions),
            }

    except Exception as e:
        logger.error("Chat agent error: %s", e)

    return _smart_fallback_response(last_user_query, context)


async def auto_organize_tasks(
    tasks: List[Dict[str, Any]],
    hours_budget: int = 12,
    context: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """Analyzes user's Kanban task board and reorganizes it into an optimal sprint schedule."""
    client_info = get_client()
    context = context or {}

    prompt = f"""You are the LevelUP AI Task & Kanban Auto-Scheduler.
Analyze the following list of user tasks across their Kanban board:
Tasks:
{json.dumps(tasks, indent=2)}

Learner Weekly Study Budget: {hours_budget} hours/week.

Your goal is to optimize their Kanban board:
1. Select 2 to 4 high-leverage tasks to move to 'IN_PROGRESS' (Today's / Current sprint) without exceeding daily capacity (~2-4 hours).
2. Ensure realistic priorities (HIGH, MEDIUM, LOW) based on deadlines and cognitive complexity.
3. Keep completed tasks in 'COMPLETED'.
4. Return a clear pedagogical rationale explaining why this schedule prevents burnout and maximizes learning velocity.

You MUST reply with a valid JSON object matching this schema:
{{
  "rationale": "Clear 2-sentence explanation of why these tasks were scheduled for today...",
  "moves": [
    {{
      "taskId": "id of task",
      "taskTitle": "task title",
      "targetStatus": "IN_PROGRESS" | "NOT_STARTED" | "COMPLETED",
      "priority": "HIGH" | "MEDIUM" | "LOW",
      "estimatedHours": number,
      "reason": "Short reason for this status/priority"
    }}
  ],
  "todaySprintHours": number,
  "suggestedNewTasks": [
    {{
      "title": "Optional new complementary task",
      "priority": "HIGH" | "MEDIUM",
      "estimatedHours": number
    }}
  ]
}}
"""

    if client_info is not None:
        try:
            response = await client_info['client'].chat.completions.create(
                model=client_info['model'],
                temperature=0.2,
                messages=[
                    {'role': 'system', 'content': 'You are a master productivity and learning scheduler. Always output valid JSON.'},
                    {'role': 'user', 'content': prompt}
                ]
            )
            content = response.choices[0].message.content or ''
            parsed = parse_llm_json(content)
            if isinstance(parsed, dict) and "moves" in parsed:
                return parsed
        except Exception as e:
            logger.error("Auto-schedule LLM error: %s", e)

    # Smart Fallback — respect hours_budget when scheduling focus tasks
    moves = []
    budgeted_hours = 0
    for idx, t in enumerate(tasks):
        t_id = t.get('id') or f"t_{idx}"
        status = t.get('status', 'NOT_STARTED')
        if status == 'COMPLETED':
            continue
        task_hours = 2  # estimated per task
        # Only promote to IN_PROGRESS while there is remaining budget
        if budgeted_hours + task_hours <= max(hours_budget, 0):
            moves.append({
                "taskId": t_id,
                "taskTitle": t.get('title', 'Task'),
                "targetStatus": "IN_PROGRESS",
                "priority": "HIGH",
                "estimatedHours": task_hours,
                "reason": "Top priority focus for today's learning sprint"
            })
            budgeted_hours += task_hours
        else:
            moves.append({
                "taskId": t_id,
                "taskTitle": t.get('title', 'Task'),
                "targetStatus": "NOT_STARTED",
                "priority": "MEDIUM",
                "estimatedHours": task_hours,
                "reason": "Queued in backlog for upcoming sessions"
            })

    return {
        "rationale": f"Re-balanced your Kanban board based on your {hours_budget}h weekly budget. Scheduled {budgeted_hours}h of focus tasks for today's active sprint.",
        "moves": moves,
        "todaySprintHours": budgeted_hours,
        "suggestedNewTasks": []
    }


async def stream_chat_response(
    messages: List[Dict[str, Any]],
    context: Optional[Dict[str, Any]] = None,
    uow: Any = None,
    store: Any = None,
    user_id: Optional[str] = None,
):
    """Async generator yielding SSE events for streaming chat responses."""
    context = context or {}
    last_user_query = ""

    for m in reversed(messages):
        if m.get("role") == "user":
            raw = m.get("content", "")
            last_user_query = raw if isinstance(raw, str) else ""
            break

    def _sse(data: Dict[str, Any]) -> str:
        return f"data: {json.dumps(data)}\n\n"

    blocked_reply = check_query_guardrail(last_user_query)
    if blocked_reply:
        yield _sse({"type": "token", "content": blocked_reply})
        yield _sse({"type": "done", "actions": [], "suggestedFollowUps": derive_follow_ups(context, [])})
        return

    client_info = get_client()

    if "github.com/" in last_user_query:
        import asyncio
        github_info = await asyncio.to_thread(_fetch_github_repo_summary, last_user_query)
        if github_info:
            context["githubInspection"] = github_info

    if client_info is None:
        fallback = _smart_fallback_response(last_user_query, context)
        yield _sse({"type": "token", "content": fallback["reply"]})
        yield _sse({"type": "done", "actions": fallback["actions"], "suggestedFollowUps": fallback["suggestedFollowUps"]})
        return

    has_image = any(m.get("image") for m in messages[-10:])
    allow_images = not has_image or bool(client_info.get("vision_model"))
    target_model = _select_chat_model(client_info, messages)
    llm_messages = _build_llm_messages(messages, context, allow_images=allow_images)
    collected_actions: List[Dict[str, Any]] = []

    try:
        # Agent loop with streaming on the final text response
        for _iteration in range(5):
            # Non-streaming call for tool-calling iterations
            try:
                response = await client_info["client"].chat.completions.create(
                    model=target_model,
                    temperature=0.25,
                    messages=llm_messages,
                    tools=AGENT_TOOLS,
                    tool_choice="auto",
                )
            except Exception:
                response = await client_info["client"].chat.completions.create(
                    model=target_model,
                    temperature=0.25,
                    messages=llm_messages,
                )

            choice = response.choices[0]
            msg = choice.message

            if hasattr(msg, "tool_calls") and msg.tool_calls:
                llm_messages.append(_serialize_tool_msg(msg))
                _dispatch_tool_calls(msg.tool_calls, llm_messages, collected_actions, uow=uow, store=store, user_id=user_id)
                continue

            safe_actions = sanitize_agent_actions(last_user_query, collected_actions)
            for act in safe_actions:
                yield _sse({"type": "tool_call", "action": act})

            # Final iteration — stream the text response
            try:
                stream = await client_info["client"].chat.completions.create(
                    model=target_model,
                    temperature=0.25,
                    messages=llm_messages,
                    stream=True,
                )
                async for chunk in stream:
                    delta = chunk.choices[0].delta if chunk.choices else None
                    if delta and delta.content:
                        yield _sse({"type": "token", "content": delta.content})
            except Exception:
                # Streaming not supported — send the already-fetched content as one chunk
                content = sanitize_reply_markdown(msg.content or "")
                if content:
                    yield _sse({"type": "token", "content": content})

            yield _sse({
                "type": "done",
                "actions": safe_actions,
                "suggestedFollowUps": derive_follow_ups(context, safe_actions),
            })
            return

    except Exception as e:
        logger.error("Stream chat error: %s", e)
        fallback = _smart_fallback_response(last_user_query, context)
        yield _sse({"type": "token", "content": fallback["reply"]})
        yield _sse({"type": "done", "actions": fallback["actions"], "suggestedFollowUps": fallback["suggestedFollowUps"]})


async def run_onboarding_agent(profile: Dict[str, Any]) -> Dict[str, Any]:
    client_info = get_client()
    if client_info is None:
        return _onboarding_fallback(profile)

    skills_str = profile.get("skills", "")
    if isinstance(skills_str, list):
        skills_str = ", ".join(skills_str)
    interests = profile.get("interests", "")
    if isinstance(interests, list):
        interests = ", ".join(interests)

    user_msg = json.dumps({
        "name": profile.get("name", ""),
        "education": profile.get("education", ""),
        "skills": skills_str,
        "interests": interests,
        "goals": profile.get("goals", ""),
        "experience": profile.get("experience", ""),
    })

    llm_messages = [
        {"role": "system", "content": ONBOARDING_SYSTEM_PROMPT},
        {"role": "user", "content": user_msg},
    ]
    collected_actions: List[Dict[str, Any]] = []

    try:
        for _iteration in range(5):
            try:
                response = await client_info["client"].chat.completions.create(
                    model=client_info["model"],
                    temperature=0.3,
                    messages=llm_messages,
                    tools=AGENT_TOOLS,
                    tool_choice="auto",
                )
            except Exception:
                response = await client_info["client"].chat.completions.create(
                    model=client_info["model"],
                    temperature=0.3,
                    messages=llm_messages,
                )

            choice = response.choices[0]
            msg = choice.message

            if hasattr(msg, "tool_calls") and msg.tool_calls:
                llm_messages.append(msg)
                for tc in msg.tool_calls:
                    args = json.loads(tc.function.arguments) if isinstance(tc.function.arguments, str) else tc.function.arguments
                    action = _tool_call_to_action(tc.function.name, args)
                    collected_actions.append(action)
                    llm_messages.append({
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": json.dumps({"status": "queued", "action": action["type"], "details": action["data"]}),
                    })
                continue

            content = msg.content or ""
            parsed = parse_llm_json(content)
            reply = parsed.get("reply", content) if isinstance(parsed, dict) else content

            return {
                "reply": reply.strip() or "Welcome to LevelUP! I've set up your workspace.",
                "actions": collected_actions,
            }

    except Exception as e:
        logger.error("Onboarding agent error: %s", e)

    return _onboarding_fallback(profile)


def _onboarding_fallback(profile: Dict[str, Any]) -> Dict[str, Any]:
    skills_raw = profile.get("skills", "")
    if isinstance(skills_raw, str):
        skill_list = [s.strip() for s in skills_raw.split(",") if s.strip()]
    else:
        skill_list = list(skills_raw) if skills_raw else []

    goal = profile.get("goals", "Software Engineer")
    actions = []

    for i, skill_name in enumerate(skill_list[:5]):
        actions.append({
            "type": "CREATE_SKILL",
            "data": {
                "title": skill_name,
                "categoryName": "From Profile",
                "priority": "HIGH" if i < 2 else "MEDIUM",
                "progress": 0,
            },
        })
        actions.append({
            "type": "CREATE_TASK",
            "data": {
                "title": f"Start learning {skill_name}: complete a beginner tutorial",
                "priority": "HIGH" if i < 2 else "MEDIUM",
                "status": "NOT_STARTED",
                "deadline": None,
                "notes": f"First step toward mastering {skill_name} for your {goal} goal.",
            },
        })

    return {
        "reply": f"Welcome to LevelUP! I've added {len(skill_list[:5])} skills from your profile and created a learning task for each. Head to your Dashboard to get started!",
        "actions": actions,
    }

