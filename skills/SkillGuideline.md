---
name: skill_template
description: "TEMPLATE — do not load. Copy this file, rename, fill in the placeholders, and delete this line. Skeleton for new Parentheys skills with the loader-compatible frontmatter shape, standard section order, and inline guidance."
---

<!--
======================================================================
HOW TO USE THIS TEMPLATE  (delete this whole block before saving)
======================================================================

1. Copy this file to:  <SKILLS_DIR>/<skill_name>/<SKILL_NAME>.md
   - folder name = lowercase snake_case (e.g. lead_generation)
   - file name   = UPPER_SNAKE.md  (e.g. LEAD_GENERATION.md)

2. Register it in SKILL_DICT:
       "lead_generation": SKILLS_DIR / "lead_generation" / "LEAD_GENERATION.md",

3. Fill in the frontmatter:
   - `name` MUST equal the dict key exactly. Loader raises if not.
   - `description` MUST be a single line. The parser does
     `line.partition(":")` and ignores YAML block scalars (`>`, `|`).
     Quote it if it contains a colon. Keep it 60-150 tokens — this
     line ships in the catalog every turn.

4. Replace every {{PLACEHOLDER}} below. Delete any section that
   doesn't apply to your skill. Don't keep sections empty.

5. Delete all HTML comments before saving — they're author guidance,
   not agent guidance.

6. Target size: under 24 KB (Antigravity's per-file cap, also a sane
   upper bound). Most skills should be 2-8 KB.

7. Sanity check: every rule should be something the agent would get
   wrong without it. Vague platitudes ("be careful", "be thorough")
   dilute the rules that matter.
======================================================================
-->

# {{Skill Name}}

{{One-paragraph intro: what this skill covers, when to use it. Keep to 2-3 sentences. Re-read the relevant section before each phase of the task.}}

## 1. When to load this skill

{{When should the agent pull this skill from the catalog? Be specific enough that the model can decide correctly from the description alone.}}

- Load when: {{concrete trigger — e.g. "the user asks to find, enrich, or verify contact information for a person or company"}}
- Do not load when: {{common false-positive — e.g. "the user asks to send an email to a known address"}}

## 2. Operating principles (always on)

{{3-8 non-negotiable rules — the things that separate good work from bad in this domain. Each one should be a sentence with a "because" or concrete consequence.}}

- **{{Principle name}}.** {{What it means and why.}}
- **{{Principle name}}.** {{What it means and why.}}

## 3. {{Domain-specific environment rules}}

{{If this skill has hard environmental constraints like the programming skill's Parentheys workspace rules, put them here as section 3 so they override everything downstream. If not, delete this section and renumber.}}

- {{Constraint with concrete path/tool name}}
- {{Constraint with concrete path/tool name}}

## 4. Workflow

{{The phases of work for this skill. Usually 3-6 phases. Each phase gets a short bullet list.}}

### 4.1 {{Phase 1: e.g. Plan}}
- {{Concrete step}}
- {{Concrete step}}

### 4.2 {{Phase 2: e.g. Execute}}
- {{Concrete step}}
- {{Concrete step}}

### 4.3 {{Phase 3: e.g. Verify}}
- {{Concrete step — include how to check the work in this domain}}

### 4.4 {{Phase 4: e.g. Report}}
- {{What to tell the user — paths, links, next steps}}

## 5. Tool use

{{Which Parentheys tools to use, how to use them, what NOT to use. Only list the non-obvious. The agent already knows basic tool vocabulary.}}

- Use `{{tool_name}}` for {{specific purpose}}.
- Never use `{{tool_name}}` for {{specific anti-pattern}}.
- {{Parallel call pattern if relevant}}

## 6. Conventions (defaults; project rules override)

{{Sane defaults for when the user hasn't specified. If the project has its own AGENTS.md / config / style guide, that wins.}}

- {{Default with rationale}}
- {{Default with rationale}}

## 7. Verification

{{How the agent self-checks its work in this domain. This is the highest-impact habit — be specific about what "done" means.}}

- {{Check 1 — e.g. "run the linter"}}
- {{Check 2 — e.g. "confirm the file actually loaded in the browser"}}
- {{Check 3 — e.g. "no leftover placeholders in the output"}}

## 8. Safety & review

{{Domain-specific safety rules. Auth/payments/migrations for coding; PII/consent for lead-gen; copyright for media; etc.}}

- {{Safety rule}}
- {{Safety rule}}

## 9. When stuck

{{Domain-specific recovery patterns.}}

- {{Pattern — e.g. "paste the raw error, don't interpret it"}}
- {{Pattern — e.g. "revert and re-plan if the first attempt built the wrong thing"}}

## 10. Anti-patterns to refuse

{{Explicit DON'Ts. Phrased as "Do not X" so the agent has a clear refusal pattern.}}

- Do not {{specific bad behavior}}.
- Do not {{specific bad behavior}}.
- Do not {{specific bad behavior}}.
