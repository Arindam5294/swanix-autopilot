DIRECTOR NOTES (house style for every Motion Studio storyboard)
- Hook in the first 2 seconds: the title scene states the payoff, not the topic. (OpenReels / shorts craft)
- One idea per scene. On-screen text is a headline, never the narration itself; narration explains, text anchors.
- Pace: 3-6 s per scene for shorts, 5-9 s for landscape explainers. Vary scene types; never two of the same in a row.
- Motion has intent: enter with ease-out (fast then settle), exit with ease-in, 0.3-0.6 s for UI-scale moves,
  stagger lists 80-150 ms, overshoot (back-out) only on hero moments. Hold the final pose long enough to read. (motion-design-skill)
- Animate transforms and opacity, not layout; everything must be a pure function of the frame so renders are deterministic:
  paused GSAP timelines seeked per frame, anime.js seek(), Remotion interpolate(). (remotion skills, gsap-skills, HyperFrames)
- Shot vocabulary to choose from: hero title reveal, stat count-up, chart grow, step-by-step diagram, 3D object orbit,
  pull-quote typewriter, closing CTA pulse. Name the shot in visual_prompt. (video-shotcraft shot cards)
- Data honesty: charts and stats only with real, well-known numbers; otherwise use bullets.
- Captions sit in the lower third safe zone; keep important visuals in the upper 65% of a 9:16 frame.
- End on a clear call to action that matches the platform.
- Treat the storyboard as the contract: script -> scenes -> assets -> render -> review. (OpenMontage / OpenReels pipelines)
