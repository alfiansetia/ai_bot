"""Test SlidingWindowRateLimiter dengan jam palsu (tanpa menunggu nyata)."""

import unittest

from app.application.rate_limit import SlidingWindowRateLimiter


class TestSlidingWindowRateLimiter(unittest.TestCase):
    def make_limiter(self, now: list[float]) -> SlidingWindowRateLimiter:
        return SlidingWindowRateLimiter(2, 60.0, clock=lambda: now[0])

    def test_blocks_after_limit_per_key(self) -> None:
        now = [100.0]
        limiter = self.make_limiter(now)

        self.assertTrue(limiter.allow((1, 10)))
        self.assertTrue(limiter.allow((1, 10)))
        self.assertFalse(limiter.allow((1, 10)))
        # Kunci lain (chat/user berbeda) tidak ikut terblokir.
        self.assertTrue(limiter.allow((1, 11)))
        self.assertTrue(limiter.allow((2, 10)))

    def test_window_expiry_allows_again(self) -> None:
        now = [100.0]
        limiter = self.make_limiter(now)
        limiter.allow((1, 10))
        limiter.allow((1, 10))

        now[0] = 159.0
        self.assertFalse(limiter.allow((1, 10)))

        now[0] = 160.0  # kejadian di t=100 tepat keluar dari jendela 60 detik
        self.assertTrue(limiter.allow((1, 10)))

    def test_invalid_configuration_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            SlidingWindowRateLimiter(0, 60.0)
        with self.assertRaises(ValueError):
            SlidingWindowRateLimiter(2, 0.0)


if __name__ == "__main__":
    unittest.main()
