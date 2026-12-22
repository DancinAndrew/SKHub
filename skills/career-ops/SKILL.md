---
name: career-ops
description: Evaluate jobs and offers, search and track job applications, and prepare for job interviews using the local career-ops runtime. Use for end-to-end job workflows and explicit career-ops modes. Standalone job-resume editing uses tech-resume; graduate admissions documents use grad-application-writer.
---

# Career operations

Choose the scope before loading the private runtime:

- Graduate admissions CV, SOP, short answers or recommender materials: use the installed `grad-application-writer` skill and stop this workflow. Do not create job-tracking records.
- Standalone job-resume, LinkedIn or cover-letter wording: use `../tech-resume/SKILL.md`. No runtime is needed unless the user explicitly asks for a career-ops mode.
- Job discovery, JD or offer evaluation, application tracking, interview preparation, or an explicit career-ops mode: use the runtime below. Its document-generation modes remain available when part of that workflow.

Resolve this skill's real directory, then the SKHub root two levels above it. The private runtime is `.local/runtime/career-ops/` beneath that root. Read its `.agents/skills/career-ops/SKILL.md` and follow the requested mode, resolving project-relative paths against the runtime root rather than the calling workspace.

The runtime and its personal-data configuration are separate prerequisites. Resolve the data directory using the runtime instructions, then check the profile, CV and tracker required by the requested mode. Runtime files being present does not establish that personal data is configured. If inputs are missing, report the specific gap and use available guidance only within the requested scope; do not claim personal matching or tracking ran. Do not initialize a data store, create placeholder profiles, invent saved records or install dependencies without authorization. Keep private runtime data outside public commits and skill discovery.
