import os, random, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from dmp_layered.ask2 import Sentence, meaning, parse, render

OK = lambda l: l in {"iron", "heme", "c1=3", "a b", 'q"x'}


class TestAsk2(unittest.TestCase):
    def rt(self, s):
        v, t, why = parse(s, OK)
        self.assertEqual(v, "PASS", why)
        self.assertEqual(render(t), s)
        return t

    def test_round_trip(self):
        for s in ['."iron" , ."heme" ; anemia?', '""?', '"" ; foo bar?', '."iron"!', '."iron" , ."heme"? : ."iron" , ."c1=3"?',
                  '(."iron" , ."heme") , ."a b"!', '."q\\"x"?']:
            self.rt(s)

    def test_comma_commutes(self):
        a = self.rt('."iron" , ."heme" , ."c1=3"?'); b = self.rt('."c1=3" , ."iron" , ."heme"?')
        self.assertEqual(meaning(a), meaning(b))

    def test_colon_ordered(self):
        a = self.rt('."iron"? : ."heme"!'); b = self.rt('."heme"! : ."iron"?')
        self.assertNotEqual(meaning(a), meaning(b))

    def test_parens_group_only(self):
        self.assertEqual(meaning(self.rt('(."iron" , ."heme")?')), meaning(self.rt('."iron" , ."heme"?')))

    def test_marks_differ(self):
        self.assertNotEqual(meaning(self.rt('."iron"?')), meaning(self.rt('."iron"!')))

    def test_rejects(self):
        for s in ['."iron"', '.""?', '."zzz"?', '."iron" ,."heme"?', '."iron" ; Bad?', '."iron"?:."heme"?', '()?', '."iron"?x']:
            self.assertEqual(parse(s, OK)[0], "OPEN", s)

    def test_empty_set(self):
        t = self.rt('""!')
        self.assertEqual(t[0].labels(), [])

    def test_random_shuffle(self):
        rng = random.Random(0); labs = ["iron", "heme", "c1=3", "a b"]
        for _ in range(200):
            x = rng.sample(labs, rng.randint(1, 4)); y = x[:]; rng.shuffle(y)
            a = render([Sentence(x, "?")]); b = render([Sentence(y, "?")])
            self.assertEqual(meaning(parse(a, OK)[1]), meaning(parse(b, OK)[1]))


if __name__ == "__main__":
    unittest.main()
