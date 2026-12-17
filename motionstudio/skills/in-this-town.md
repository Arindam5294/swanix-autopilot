# Template: "In this town, everybody ___ except me"

Brief pattern (case-insensitive, `town` may be city / house / class / office / hostel / family / world):

    In this town, everybody <does X>... except me. <punchline>

Example: `In this town, everybody is partying... except me. Kyunki mera GATE hai bhai.`

## Beat sheet (times follow the voice lines; cuts snap to the music beat)
| # | shot | camera | what happens | look |
|---|---|---|---|---|
| 1 | town street at night, party glowing at the far end | crane down from rooftops, lens flare on street lamps | title "In this town, everybody" (top third); townspeople walk | moonlight |
| 2 | block party: neon dance floor flashing on the beat, moving spotlights with volumetric beams, confetti, DJ booth | orbit + handheld, f/7 on the hero dancer | 12 dancers, tempo-locked moves; title "is partying" with hand-drawn stars | neon-night |
| 3 | (long party only) punch-in on the hero dancer | push + handheld, f/12, **whip-pan out** | | neon-night |
| 4 | the lone student's room, party light pulsing through the window | **whip-pan in**, slow push from behind | title "except me." | warm-tungsten |
| 5 | close-up across the desk | **smash cut** (flash), rack focus GATE book -> face, f/16 | he looks up and says the punchline, lip-synced; card title + doodle underline | warm-tungsten |
| 6 | button | crane up and away, fade out | back to the books; music muffled through the wall | warm-tungsten |

Sound: music plays full in the street/party shots and low-passed (heard through the wall) in the room;
voice ducks the music. Lines 1-2 are the narrator (no mouth), the punchline is spoken by "me" (lip-sync).
Hinglish punchlines get a Hindi TTS voice (hi-IN-MadhurNeural) when TTS is used; a user recording
(`voice_url`) replaces TTS and the lines are timed on its speech regions.

Swap the activity (`everybody is studying`, `everybody has a girlfriend`) and punchline freely; the crowd set is
the party for now. For other worlds, write a JSON script (see cinematography.md).
