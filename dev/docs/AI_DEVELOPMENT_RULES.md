# AI Development Rules for URV

This document establishes standard operating instructions for AI agents working on the URV (Universal Regulatory Viewer) project.

## Project Context

Before performing work, review these authoritative documents in this order:

1. [PROJECT_OVERVIEW.md](PROJECT_OVERVIEW.md) — Purpose, capabilities, and current scope
2. [CURRENT_STATE.md](CURRENT_STATE.md) — What is implemented, partially implemented, and planned
3. [ARCHITECTURE.md](ARCHITECTURE.md) — Code structure, data flow, and design patterns
4. [SESSION_HANDOFF.md](SESSION_HANDOFF.md) — Recent session summary and next recommended tasks

These documents are the source of truth. Cross-reference them with:
- `PRODUCT_VISION_AND_LOG.txt` — Product vision, future direction, and licensing concepts
- `DECISIONS.md` — Durable architectural and product decisions
- `KNOWN_LIMITATIONS.md` — Known constraints and limitations

URV is a Windows PySide6 desktop application for navigating regulatory submissions. It currently supports eCTD and non-eCTD content, with Define-XML and E2B(R3) safety data parsing. The application is source-first; packaged executables in `dist/` may be stale.

## Development Workflow

### Before Making Changes

1. **Understand the request thoroughly** — Do not assume or guess the scope. Ask for clarification if needed.
2. **Review only relevant files** — Identify which modules, data models, or UI components are affected.
3. **Check for existing patterns** — Look for similar functionality before implementing new code.
4. **Avoid broad refactoring** — Minimize unnecessary restructuring unless the request explicitly requires it.

### Code Changes

1. **Follow existing patterns** — Match the style, structure, and conventions of surrounding code.
2. **Preserve functionality** — Verify that existing behavior is not broken by your changes.
3. **Make targeted changes** — Small, surgical edits are preferred over large rewrites.
4. **Avoid code duplication** — Reuse existing components and helper functions when possible.
5. **Consider performance** — Regulatory submissions can be large; avoid inefficient file/data operations.
6. **Maintain backwards compatibility** — Where practical, support existing user data and settings without data loss.

### Testing

1. **Run relevant test suites** — Execute tests for modified modules before completing the task.
2. **Use existing test files** — The project includes `test_*.py` modules in the root directory.
3. **Verify no regressions** — Check that unrelated tests still pass.
4. **Document test evidence** — Record what was tested and any limitations found.

## Documentation Requirements

Update project documentation when appropriate:

- **Always update [CURRENT_STATE.md](CURRENT_STATE.md)** after completing features — move items from "Planned" to "Implemented" or adjust constraints in "Partially implemented".
- **Update [ARCHITECTURE.md](ARCHITECTURE.md)** if you add new modules, change data flow, or introduce new components.
- **Add entries to [DECISIONS.md](DECISIONS.md)** only for major architectural or product decisions, not routine bug fixes.
- **Update [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md)** when limitations are identified or resolved.
- **Update [SESSION_HANDOFF.md](SESSION_HANDOFF.md)** at the end of development sessions (see Session End Procedure).

Keep documentation concise and focused. Avoid duplicating details across multiple documents.

## Code Quality Expectations

- **Avoid duplicate logic** — Extract common patterns into reusable functions or components.
- **Reuse existing components** — Before creating new UI elements, dialogs, or data models, check if similar ones exist.
- **Favor maintainability** — Code should be readable and understandable to future maintainers, including AI agents.
- **Consistency** — Keep code style consistent with surrounding files. Match indentation, naming conventions, and patterns.
- **Regulatory data fidelity** — Preserve accuracy in regulatory content. Do not alter source submission records.
- **Performance** — Consider memory and processing time when handling large applications or multiple submissions.

## URV-Specific Principles

- **Universal content support** — URV aims to handle both eCTD and non-eCTD regulatory content.
- **Data preservation** — Source regulatory records must not be altered by viewer actions. All changes are read-only from the submission's perspective.
- **User transparency** — Prefer explicit user controls over hidden automation. When the application cannot resolve a reference or determine state, report it clearly rather than guessing.
- **Regulatory traceability** — User edits, classifications, and overrides are persisted per record. Historical data is preserved; changes are not destructive.
- **Not a validator** — Review features are practical aids, not formal regulatory validators. Never imply standards compliance or regulatory acceptance.

## Session Start Procedure

At the beginning of a development session:

1. **Read the required project memory** in order:
   - [PROJECT_OVERVIEW.md](PROJECT_OVERVIEW.md)
   - [CURRENT_STATE.md](CURRENT_STATE.md)
   - [ARCHITECTURE.md](ARCHITECTURE.md)
   - [SESSION_HANDOFF.md](SESSION_HANDOFF.md)

2. **Summarize your understanding** — Confirm what URV is, what is currently implemented, and the current architecture.

3. **Identify priorities** — Check [CURRENT_STATE.md](CURRENT_STATE.md) "Current development priorities" and [SESSION_HANDOFF.md](SESSION_HANDOFF.md) "Next Recommended Tasks".

4. **Request direction** — Ask the user which task to focus on before making major changes.

## Session End Procedure

At the end of a development session:

1. **Update documentation** — Make required documentation changes (see Documentation Requirements).

2. **Update [SESSION_HANDOFF.md](SESSION_HANDOFF.md)** with:
   - **Completed Today** — Features or fixes completed and tested
   - **In Progress** — Work started but not finished
   - **Next Recommended Tasks** — Priority items for the next session
   - **Known Issues** — Blockers, limitations, or unresolved problems
   - **Files Modified** — List of changed source and documentation files
   - **Notes For Next Session** — Context, decisions, or caveats for continuity

3. **Record decisions** — Add dated entries to [DECISIONS.md](DECISIONS.md) only if a real architectural or product decision was made (not routine changes).

4. **Verify test status** — Note which test suites were run and any failures or limitations.

5. **Provide a summary** — End with a compact handoff optimized for the next session: what changed, what remains, and the first recommended action.

## Key Principles

- **Source is truth** — Active source files in the repository root are authoritative. Backups and old versions in `Back-ups/` should not be used.
- **Preserve history** — Do not rewrite sequences, delete historical choices, or discard original submission data.
- **Document your work** — Leave clear commit messages, code comments where needed, and updated handoff notes for the next session.
- **Communicate constraints** — If a request conflicts with existing architecture or introduces a limitation, explain it clearly rather than silently compromising.

## Contacts and References

- **Product Vision:** `PRODUCT_VISION_AND_LOG.txt` — consult for product direction and strategic decisions
- **Evaluation User Manual:** [URV_USER_MANUAL.docx](../URV_USER_MANUAL.docx); historical drafting notes remain in `2026_11_07 USER MANUAL DRAFTING.txt`
- **Demo / Manual Testing:** [TESTING_GUIDE.docx](../URV_DEMO_SUBMISSION/TESTING_GUIDE.docx) in [URV_DEMO_SUBMISSION](../URV_DEMO_SUBMISSION/)
- **Design Principles:** `2026_11_05 DESIGN_PRINCIPLES.txt`
- **Supported File Types:** `Non-eCTD Content - Supported File Types.txt`
- **Reference Materials:** See `Reference materials/` (kept in `C:\Users\mmatt\OneDrive\URV docs\Reference materials\`, outside the repository) for FDA guidance, eCTD standards, and E2B documentation

---

**Last Updated:** 2026-11-14  
**Next Review:** After major feature completion or product milestone
