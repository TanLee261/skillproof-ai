import math
import unittest

from smoke_bge_m3 import validate_embeddings


class EmbeddingValidationTests(unittest.TestCase):
    def test_accepts_finite_normalized_1024_dimension_vectors(self):
        vector = [0.0] * 1024
        vector[0] = 1.0
        validate_embeddings([vector], expected_rows=1)

    def test_rejects_wrong_shape_empty_and_non_normalized_vectors(self):
        for vectors in ([], [[1.0]], [[0.0] * 1024], [[1.0] * 1024]):
            with self.subTest(shape=[len(v) for v in vectors]):
                with self.assertRaises(ValueError):
                    validate_embeddings(vectors, expected_rows=1)

    def test_rejects_non_finite_values(self):
        for value in (math.nan, math.inf, -math.inf):
            vector = [0.0] * 1024
            vector[0] = value
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    validate_embeddings([vector], expected_rows=1)


if __name__ == "__main__":
    unittest.main()
