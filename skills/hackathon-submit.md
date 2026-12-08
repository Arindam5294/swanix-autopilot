# hackathon-submit.md — Ship a hackathon project

## Goal
Turn a working prototype into a submission that judges can open, run and understand in 2 minutes.

## Deliverables

### 1. README.md (must contain all 5)
- **Problem** — 2–3 lines: who is affected and why it matters.
- **Solution** — what you built and how it solves the problem.
- **Demo link** — live URL (Render / Vercel / Streamlit / IPFS).
- **Architecture** — a short diagram or 3–5 bullet flow (frontend → API → data).
- **How to run** — exact commands: `pip install -r requirements.txt`, `uvicorn app.main:app`, etc.

### 2. Demo video — 60–90 seconds
- Record the live product: show the problem screen → the fix → the result.
- Keep it under 90s; judges won't watch more. Include a voiceover or captions.

### 3. Screenshots
- 3–5 clean screenshots (landing, core feature, result) added under `screenshots/` and embedded in the README.

### 4. Submit before the deadline
- Find the exact submission portal (Devpost / DoraHacks / official site / Typeform).
- Fill every required field; link GitHub, demo, video, screenshots.
- **Save the confirmation** (submission page, email receipt, or a screenshot) as proof.

## Timeline (suggested)
- Day 1: scaffold repo, write README skeleton, first working slice.
- Day 2: finish core feature, deploy demo, record video.
- Day 3 (deadline day): polish, submit early — never submit in the last 10 minutes.

## Gotchas
- Submit at least 2 hours before deadline — portals lag under load.
- Test your demo link on an incognito/private window before embedding it.
- Keep the video under the portal's size limit (often 100 MB) — compress with HandBrake.
- Re-read the README as a stranger: can someone clone, run and reproduce it in 5 minutes?
