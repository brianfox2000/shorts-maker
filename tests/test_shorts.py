"""Run with: python3 -m unittest discover tests   (no internet or key needed)"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import shorts


def say(text, start=0.0, step=0.3):
    return [{"word": w, "start": start + i * step, "end": start + i * step + 0.25}
            for i, w in enumerate(text.split())]


def settings(**kw):
    return {**shorts.DEFAULTS, **kw}


def lines(captions):
    return [" ".join(w["text"] for w in c["words"]) for c in captions]


class Captions(unittest.TestCase):
    def test_breaks_at_sentence_end_and_word_limit(self):
        got = shorts.build_captions(say("Hey there. one two three four five"), 3, settings())
        self.assertEqual(lines(got), ["Hey there.", "one two three four", "five"])

    def test_breaks_at_a_pause(self):
        got = shorts.build_captions(say("wait for") + say("it now", start=2), 3, settings())
        self.assertEqual(lines(got), ["wait for", "it now"])

    def test_corrections_keep_punctuation_and_capital_i(self):
        got = shorts.build_captions(say("i like clod, okay"), 2, settings(corrections={"clod": "Claude"}))
        self.assertEqual(lines(got), ["I like Claude, okay"])

    def test_highlight(self):
        got = shorts.build_captions(say("so much Freedom!"), 2, settings(highlight=["freedom"]))
        self.assertEqual([w["highlight"] for w in got[0]["words"]], [False, False, True])

    def test_captions_never_overlap_and_reach_the_end(self):
        got = shorts.build_captions(say("a b c d e f g h i j"), 4, settings())
        for one, two in zip(got, got[1:]):
            self.assertEqual(one["from"] + one["durationInFrames"], two["from"])
        self.assertEqual(got[-1]["from"] + got[-1]["durationInFrames"], 4 * shorts.FPS)

    def test_no_words(self):
        self.assertEqual(shorts.build_captions([], 1, settings()), [])


if __name__ == "__main__":
    unittest.main()
