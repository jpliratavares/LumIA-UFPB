import unittest
from apps.api.sigaa_sync_service import normalize_course_name

class TestNormalizeCourseName(unittest.TestCase):

    def test_normalize_course_name(self):
        # Test replacing underscores with spaces
        self.assertEqual(normalize_course_name("INTRODUCAO_A_PROGRAMACAO"), "INTRODUCAO A PROGRAMACAO")

        # Test removing accents
        self.assertEqual(normalize_course_name("INTRODUÇÃO_A_PROGRAMACÃO"), "INTRODUCAO A PROGRAMACAO")

        # Test mixed case
        self.assertEqual(normalize_course_name("Calculo_I"), "Calculo I")

        # Test empty string
        self.assertEqual(normalize_course_name(""), "")

if __name__ == "__main__":
    unittest.main()