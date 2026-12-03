import unittest

from humanizer.detector import analyze
from humanizer.protect import protect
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
        self.assertEqual(self.r("Kafka - это брокер."), "Kafka — это брокер.")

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


if __name__ == "__main__":
    unittest.main()
