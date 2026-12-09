import unittest

from humanizer.detector import analyze
from humanizer.protect import protect
from humanizer.lang import detect
from humanizer.rules import apply_rules


class RulesTest(unittest.TestCase):
    def r(self, s: str) -> str:
        return apply_rules(s).strip()

    def test_intro_removed_and_capitalized(self):
        self.assertEqual(self.r("Стоит отметить, что кэш ускоряет ответ."), "Кэш ускоряет ответ.")
        self.assertEqual(self.r("Это быстро. Важно понимать, что память конечна."), "Это быстро. Память конечна.")

    def test_chatbot_tail_removed(self):
        self.assertEqual(self.r("Настройка готова. Надеюсь, это поможет! Если у вас остались вопросы, пишите."),
                         "Настройка готова.")

    def test_dannyj_but_not_data(self):
        self.assertEqual(self.r("В данном случае данные пишутся в лог."), "В этом случае данные пишутся в лог.")

    def test_bureaucratic(self):
        self.assertEqual(self.r("Сервис осуществляет проверку для того, чтобы избежать ошибок."),
                         "Сервис выполняет проверку, чтобы избежать ошибок.")
        self.assertEqual(self.r("Для того чтобы начать, в настоящее время нужен ключ."),
                         "Чтобы начать, сейчас нужен ключ.")

    def test_typography_dash(self):
        self.assertEqual(self.r("Kafka - это брокер."), "Kafka – это брокер.")
        self.assertEqual(self.r("Kafka — это брокер."), "Kafka – это брокер.")

    def test_code_protected(self):
        src = "Стоит отметить, что `данный_флаг - true` и ```\nосуществить()\n```"
        p = protect(src)
        out = p.restore(apply_rules(p.text))
        self.assertIn("`данный_флаг - true`", out)
        self.assertIn("осуществить()", out)
        self.assertTrue(out.startswith("`данный_флаг"))


class DetectorTest(unittest.TestCase):
    def test_ai_text_scores_higher(self):
        ai = ("Стоит отметить, что Docker является мощным инструментом, который играет ключевую роль "
              "в современной разработке. Данная технология позволяет эффективно осуществлять развёртывание. "
              "Надеюсь, эта информация была полезной!")
        human = "Docker упаковывает приложение вместе с зависимостями. Запустили контейнер — и оно работает так же, как у коллеги."
        self.assertGreater(analyze(ai).score, analyze(human).score + 30)


class EnglishTest(unittest.TestCase):
    def r(self, s: str) -> str:
        return apply_rules(s, "en").strip()

    def test_detect(self):
        self.assertEqual(detect("Redis is a cache."), "en")
        self.assertEqual(detect("Redis — это кэш для `GET key`."), "ru")
        self.assertEqual(detect("Сервис использует Kubernetes, Docker и Redis."), "ru")

    def test_intro_removed(self):
        self.assertEqual(self.r("It's worth noting that the cache is cold."), "The cache is cold.")
        self.assertEqual(self.r("It is fast. Moreover, it is small."), "It is fast. It is small.")

    def test_chatbot_tail(self):
        self.assertEqual(self.r("Setup is done. I hope this helps! Feel free to ask."), "Setup is done.")

    def test_simplify(self):
        self.assertEqual(self.r("We utilize Redis in order to cache data prior to the write."),
                         "We use Redis to cache data before the write.")
        self.assertEqual(self.r("It is able to scale."), "It can scale.")

    def test_code_protected(self):
        src = "Moreover, `utilize_flag in order to` stays."
        p = protect(src)
        self.assertIn("`utilize_flag in order to`", p.restore(apply_rules(p.text, "en")))

    def test_ai_text_scores_higher(self):
        ai = ("It's worth noting that Docker is a powerful tool that plays a crucial role in modern development. "
              "It allows teams to leverage seamless deployment in order to streamline delivery. "
              "I hope this helps!")
        human = "Docker packs an app with its dependencies. We started the container and it behaved just like on a colleague's laptop."
        self.assertGreater(analyze(ai, "en").score, analyze(human, "en").score + 30)


if __name__ == "__main__":
    unittest.main()
