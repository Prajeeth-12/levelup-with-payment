# LevelUP — App Overview, Tools & Sequential User Guide

## What LevelUP Does
**LevelUP** is a **self-study & career execution platform** built with React, FastAPI, and a 3NF relational database. It helps self-taught learners and career switchers move from *"I don't know what to study next"* to a structured roadmap, daily Kanban execution, AI-assisted practice/reviews, and a shareable proof-of-work portfolio—with **Free** (`1` active roadmap, `2` JD gap analyses/month) and **Pro** (`Monthly / Annual` unlimited AI tools) tiers.

---

## Built-In Tools

| Tool / Area | Route | What It Provides |
| :--- | :--- | :--- |
| **Home Command Center** | `/dashboard` | Daily greeting, readiness/progress KPIs, active roadmap phase tracker, multi-roadmap switcher, and Today's Tasks quick-add list. |
| **JD Skill Gap Analyzer** | `/planner` | Uploads your resume (`PDF`, `DOCX`, `TXT`), compares it against a pasted Job Description or role/tool preset, calculates match %, lists missing skills & hours-to-learn, and atomically adopts a roadmap + starter tasks. |
| **AI Study Path & Drills** | `/planner?tab=path` | Generates personalized conversational learning plans with **Explain**, **Milestone AI Chat**, **Diagnostic Quiz**, **Project Spec Generator**, **Code Review**, and **Adaptive Re-planning** modals. |
| **Kanban Task Board** | `/tasks` | 3-column drag-and-drop board (`To Do`, `In Progress`, `Completed`) with search, priorities, deadlines, slide-over editor, and **AI Auto-Schedule**. |
| **Skills & Career Goals** | `/skills`, `/skills/:id` | Active Career Goals strip (with 1-click `Map Gap ->`), skill categories, mastery progress bars, subskill checklists, markdown notes, and AI subskill/time-estimate actions. |
| **Portfolio & Public Share** | `/portfolio`, `/u/:username` | Skill mastery overview, JSON / HTML-PDF export, portfolio project management, and a public unauthenticated `/u/:username` showcase page. |
| **Global AI Assistant** | Topbar `Ask AI` (`Ctrl + /`) | Streaming AI drawer with voice input, image/diagram upload, GitHub repo inspection, mock interview practice, and human-in-the-loop task/skill actions. |
| **Pro Plan & Billing** | `/pricing` | Compares Free vs. Pro Monthly/Annual plans, displays monthly gap-analysis quota usage, and starts checkout. |
| **Account & Data** | `/profile`, `/profile?tab=account` | Study profile editor (`target_role`, `hours_per_week`, `learning_pace`, skills, experience) and portable JSON data export. |

---

## Sequential User Actions (Step-by-Step Workflow)

1. **Sign In & Set Up Study Profile (`/login` → `/profile-setup` or `/profile`)**
   * Create/sign in to your account and set your target role, current skills, experience, learning pace (`slow` / `medium` / `fast`), and weekly study hours (`1–60 hrs/week`).

2. **Define a Target Career Goal (`/skills`)**
   * Click **`+ Goal`**, enter your target role (e.g., *Backend Python Engineer*), and click **`Map Gap ->`** to jump directly into the Planner.

3. **Analyze Your Skill Gap & Adopt a Roadmap (`/planner`)**
   * Upload your resume (`PDF`, `DOCX`, or `TXT`), paste a target Job Description (or pick a preset), set your weekly hours, and run the analysis.
   * Review matched vs. missing skills and estimated hours, then click **`Set as My Roadmap`** to atomically create your active roadmap, tracked skills, and starter tasks.

4. **Generate Custom Drills & Projects (`/planner?tab=path`)**
   * Switch to **`AI Study Path & Drills`** to generate a custom path, take an **AI Diagnostic Quiz** to check existing knowledge, generate a **Project Spec**, or submit work for an **AI Code Review**.

5. **Execute Daily Study Tasks (`/dashboard` & `/tasks`)**
   * Check **Today's Tasks** on **Home** (`/dashboard`) or open the **Tasks** Kanban board (`/tasks`).
   * Use **AI Auto-Schedule** to organize tasks into your weekly bandwidth, drag cards across `To Do → In Progress → Completed`, and mark phases done as you progress.

6. **Track Skill Mastery & Notes (`/skills` & `/skills/:id`)**
   * Open any skill to check off **subskills** (which automatically rolls up mastery `%`), write study notes, view linked tasks, or run **Generate subskills** / **Estimate time**.

7. **Use the AI Tutor Anytime (`Ask AI` or `Ctrl + /`)**
   * Ask follow-up questions, upload an architecture diagram or screenshot, inspect a GitHub repository, run mock interview questions, or approve AI-suggested tasks/skills.

8. **Upgrade to Pro When Needed (`/pricing`)**
   * Track your Free monthly quota (`2` JD gap analyses/month, `1` active roadmap) and upgrade to **Pro Monthly** or **Pro Annual** to unlock unlimited roadmaps, unlimited gap analyses, and full AI coaching tools.

9. **Export & Share Your Proof-of-Work (`/portfolio` → `/u/:username`)**
   * Review your completed skills and projects on **Portfolio**, export as **JSON** or **HTML/PDF**, or click **`Share Public Link`** to copy your public `/u/:username` portfolio URL.
