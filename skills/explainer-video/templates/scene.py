"""Scene template: copy to episodes/<ep>/scenes/<pN>_s<k>_<name>.py and list it in scenes/<part>.txt
as `<file>.py <ClassName>`. Render through `ev preview` / `ev build` (they put the kit on the path).
"""
from manim import *  # noqa: F401,F403

from kit.components import *  # noqa: F401,F403
from kit.narrated import NarratedScene
from kit.style import *  # noqa: F401,F403


class P2S6Example(NarratedScene):
    def construct(self):
        label = segment_label("6｜段落標題")
        hint = tag("示意")
        card = word_card("it").move_to(ORIGIN)

        with self.beat("6-1"):                       # audio of beat 6-1 starts BEAT_PRE after this line
            self.play(FadeIn(label), FadeIn(card), run_time=0.8)
            self.cue("關鍵詞")                       # wait until 「關鍵詞」 is about to be spoken
            self.play(card.animate.set_color(FOCUS), FadeIn(hint), run_time=0.6)
        # leaving the block waits for the audio to end (+ BEAT_TAIL) and records QA

        with self.beat("6-2"):
            self.play(FadeOut(self.everything()), run_time=0.6)   # everything() never removes subtitles
