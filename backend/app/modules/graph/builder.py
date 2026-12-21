from typing import Any, Dict, List, Optional

from app.domain.enums import SkillStatus
from app.domain.models import Roadmap, Task, UserSkill, VaultNote

STATUS_COLORS = {
    SkillStatus.COMPLETED: "#10b981",
    SkillStatus.IN_PROGRESS: "#f97316",
    SkillStatus.NOT_STARTED: "#64748b",
}


class GraphBuilder:
    """Pure builder merging 3NF Roadmaps/Skills and VaultNotes into a graph payload."""

    @staticmethod
    def build(
        skills: List[UserSkill],
        roadmaps: List[Roadmap],
        notes: List[VaultNote],
        tasks: Optional[List[Task]] = None,
        mode: str = "all",
    ) -> Dict[str, List[Dict[str, Any]]]:
        nodes: List[Dict[str, Any]] = []
        links: List[Dict[str, Any]] = []
        seen_ids: set[str] = set()

        def add_node(node: Dict[str, Any]) -> None:
            if node["id"] not in seen_ids:
                seen_ids.add(node["id"])
                nodes.append(node)

        include_skills = mode in ("all", "skills")
        include_vault = mode in ("all", "vault")

        if include_skills:
            for us in skills:
                add_node({
                    "id": f"skill:{us.id}",
                    "entity_id": us.id,
                    "type": "skill",
                    "label": us.skill.name if us.skill else us.id,
                    "status": us.status.value,
                    "progress": us.progress,
                    "color": STATUS_COLORS.get(us.status, "#64748b"),
                    "val": 6 + round(us.progress / 25),
                })

            for rm in roadmaps:
                rm_node_id = f"roadmap:{rm.id}"
                add_node({
                    "id": rm_node_id,
                    "entity_id": rm.id,
                    "type": "roadmap",
                    "label": rm.title,
                    "is_active": rm.is_active,
                    "color": "#ea580c" if rm.is_active else "#94a3b8",
                    "val": 10 if rm.is_active else 6,
                })
                for phase in rm.phases or []:
                    ph_node_id = f"phase:{phase.id}"
                    add_node({
                        "id": ph_node_id,
                        "entity_id": phase.id,
                        "type": "phase",
                        "label": phase.title,
                        "status": phase.status.value,
                        "color": "#f59e0b",
                        "val": 7,
                    })
                    links.append({"source": rm_node_id, "target": ph_node_id, "kind": "has_phase"})

        if include_vault:
            linked_task_ids = {n.task_id for n in notes if n.task_id}
            for t in (tasks or []):
                if t.id not in linked_task_ids and not t.vault_folder:
                    continue
                etd_suffix = f" · {t.estimated_minutes}m" if t.estimated_minutes else ""
                task_node_id = f"task:{t.id}"
                add_node({
                    "id": task_node_id,
                    "entity_id": t.id,
                    "type": "task",
                    "label": f"{t.title}{etd_suffix}",
                    "vault_folder": t.vault_folder,
                    "estimated_minutes": t.estimated_minutes,
                    "status": t.status.value,
                    "color": "#f59e0b",
                    "val": 7,
                })
                if include_skills and t.user_skill_id and f"skill:{t.user_skill_id}" in seen_ids:
                    links.append({
                        "source": task_node_id,
                        "target": f"skill:{t.user_skill_id}",
                        "kind": "for_skill",
                    })

            for note in notes:
                note_node_id = f"note:{note.id}"
                add_node({
                    "id": note_node_id,
                    "entity_id": note.id,
                    "type": "note",
                    "label": note.title,
                    "file_path": note.file_path,
                    "task_id": note.task_id,
                    "tags": note.tags_json or [],
                    "excerpt": note.content_excerpt,
                    "color": "#6366f1",
                    "val": 5 + min(len(note.outgoing_links or []), 5),
                })

                if note.task_id and f"task:{note.task_id}" in seen_ids:
                    links.append({
                        "source": note_node_id,
                        "target": f"task:{note.task_id}",
                        "kind": "in_task_folder",
                    })

                if include_skills and note.user_skill_id and f"skill:{note.user_skill_id}" in seen_ids:
                    links.append({
                        "source": note_node_id,
                        "target": f"skill:{note.user_skill_id}",
                        "kind": "documents_skill",
                    })

                for lk in note.outgoing_links or []:
                    if lk.target_note_id:
                        links.append({
                            "source": note_node_id,
                            "target": f"note:{lk.target_note_id}",
                            "kind": "wikilink",
                        })

        return {"nodes": nodes, "links": links}
