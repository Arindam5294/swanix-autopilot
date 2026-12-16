# Gemini notes (from google-gemini/gemini-skills + the Veo / Nano Banana quickstart)

- Storyboards use `generateContent` with `responseMimeType: application/json` (model `GEMINI_MODEL`, default `gemini-2.5-flash`),
  then fall back to Groq and OpenRouter. Free-tier keys work for this step.
- Images ("Nano Banana"): `generateContent` with `responseModalities: ["IMAGE"]` and `imageConfig.aspectRatio`
  (model `MS_IMAGE_MODEL`, default `gemini-2.5-flash-image`). Usually needs a paid tier; the montage engine skips it on error.
- Video: the Veo 3.1 *preview* models were shut down in the Gemini API on 2026-10-22. The successor is
  `gemini-omni-1.2-flash` on the Interactions API (`POST /v1beta/interactions`, `response_format.type = video`,
  `aspect_ratio 9:16|16:9`, clip 3-15 s, base64 MP4 in `steps[].content[]`). Paid tier only.
  Set `VEO_MODEL` to try a legacy `predictLongRunning` model if your project still has one.
- Any 403/429/billing/quota error -> the run logs `ENGINE FALLBACK` and renders the same storyboard with Remotion.
- The quickstart repo is archived; its model ids (veo-3.0-*, gemini-2.5-flash-image-preview) no longer work.
