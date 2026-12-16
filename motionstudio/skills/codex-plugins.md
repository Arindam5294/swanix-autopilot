# Notes from openai/codex + openai/plugins (agent plugin skills)

Distilled in our own words; nothing copied. Upstream: https://github.com/openai/codex , https://github.com/openai/plugins (see their licences).

- Remotion plugin idea: keep compositions prop-driven and deterministic (frame -> pixels), render with the CLI, verify stills
  before full renders. Motion Studio does this: `web/` takes the plan as props; `npx remotion still` is used for spot checks.
- HyperFrames plugin idea: HTML + seekable GSAP timeline registered on `window.__timelines`; lint/check before render.
  Motion Studio's `engines/hyperframes.py` writes exactly that contract.
- Game-studio plugin idea: plan assets and scenes as data first, then generate code against the data. Same as our storyboard JSON.
- The OpenAI-key features from the user's third list (imagegen, speech, Sora sample app) are intentionally NOT included:
  no OPENAI_API_KEY is read by the workflow.
