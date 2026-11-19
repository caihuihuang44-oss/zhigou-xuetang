"""Versioned, salted password hashes using the Python standard library."""
import hashlib
import hmac
import secrets

SCHEME = 'pbkdf2_sha256'
ITERATIONS = 600_000


def hash_password(password):
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt, ITERATIONS)
    return f'{SCHEME}${ITERATIONS}${salt.hex()}${digest.hex()}'


def verify_password(password, encoded):
    try:
        scheme, count, salt, expected = encoded.split('$')
        rounds = int(count)
        if scheme != SCHEME or not 600_000 <= rounds <= 2_000_000 or len(salt) != 32 or len(expected) != 64:
            return False
        actual = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), bytes.fromhex(salt), rounds)
        return hmac.compare_digest(actual, bytes.fromhex(expected))
    except (ValueError, TypeError, AttributeError):
        return False
