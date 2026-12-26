from typing import Any, Dict, List

from app.services.llm_client import ask_ai


def _make_subskills(skill_name: str) -> List[Dict[str, Any]]:
    base = [
        f'{skill_name} fundamentals',
        f'{skill_name} core concepts',
        f'{skill_name} practice exercises',
        f'{skill_name} real-world project',
    ]
    return [{'title': item, 'done': False} for item in base]


async def generate_subskills(payload: Dict[str, Any]) -> Dict[str, Any]:
    skill_name = payload.get('skillName') or payload.get('courseLink') or 'Skill'
    fallback = {
        'skillName': skill_name,
        'subskills': _make_subskills(skill_name),
        'source': 'fallback',
    }
    system_prompt = (
        'Generate 5 to 8 practical learning subskills as strict JSON with keys '
        '"skillName" (string) and "subskills" (non-empty array of {"title": string, "done": false}).'
    )
    return await ask_ai(system_prompt, payload, fallback)


async def time_estimate(payload: Dict[str, Any]) -> Dict[str, Any]:
    difficulty = (payload.get('difficulty') or 'MEDIUM').upper()
    hours = {'HIGH': 24, 'MEDIUM': 16, 'LOW': 8}.get(difficulty, 12)
    fallback = {
        'skillName': payload.get('skillName', ''),
        'estimatedHours': hours,
        'source': 'fallback',
    }
    system_prompt = 'Return JSON with skillName and estimatedHours only.'
    return await ask_ai(system_prompt, payload, fallback)
