"""Run isolated authentication tests without modifying the application database."""
if __name__ == "__main__":
    import unittest
    unittest.main(module="backend.test_security")
