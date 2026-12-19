import os
from math import gcd, isqrt

# Deterministic Miller-Rabin bases for n < 2^64.
_BASES = (2, 325, 9375, 28178, 450775, 9780504, 1795265022)

# Small primes for trial division. Limit 200 beat 30/47/100/1000 on the
# public examples: it strips the 101..200 factors smooth/mixed numbers
# often carry (saving a Miller-Rabin + rho round) for 21 extra mod tests.
def _small_primes(limit=200):
    sieve = bytearray(b"\x01") * (limit + 1)
    sieve[0:2] = b"\x00\x00"
    for i in range(2, isqrt(limit) + 1):
        if sieve[i]:
            sieve[i * i :: i] = b"\x00" * len(sieve[i * i :: i])
    return [i for i, v in enumerate(sieve) if v]

_SMALL = _small_primes()


def _is_prime(n):
    if n < 2:
        return False
    # No small-prime precheck: every caller passes a number whose prime
    # factors are all > 200 (trial division stripped the rest, and rho
    # splits / square roots only inherit those factors), so the precheck
    # could never fire. The 7-base test alone decides all n < 2^64.
    d = n - 1
    s = (d & -d).bit_length() - 1
    d >>= s
    # Above the largest base, a % n is always a itself; skip the mod.
    bases = _BASES if n > 1795265022 else [a % n for a in _BASES if a % n]
    for a in bases:
        x = pow(a, d, n)
        if x == 1 or x == n - 1:
            continue
        for _ in range(s - 1):
            x = (x * x) % n
            if x == n - 1:
                break
        else:
            return False
    return True


def _pollard(n):
    """Return a nontrivial factor of composite n (Brent's rho, batched gcd)."""
    if n % 2 == 0:
        return 2
    if n % 3 == 0:
        return 3
    # Deterministic start/constant derived from n; retry with new constants
    # when a cycle closes without a factor (g == n after backtracking).
    c = 1
    while True:
        y = (n % 1000003) + 2
        m = 128
        g = 1
        r = 1
        q = 1
        x = ys = 0
        while g == 1:
            x = y
            for _ in range(r):
                y = (y * y + c) % n
            k = 0
            while k < r and g == 1:
                ys = y
                lim = m if m < r - k else r - k
                # Unrolled batch: fold 8 differences into q with a single
                # mod (the product stays under ~500 bits, so the C-level
                # multiply beats 7 extra Python-level mod operations;
                # deferring the mod over the whole 128 batch was slower).
                while lim >= 8:
                    y = (y * y + c) % n
                    d1 = x - y
                    y = (y * y + c) % n
                    d2 = x - y
                    y = (y * y + c) % n
                    d3 = x - y
                    y = (y * y + c) % n
                    d4 = x - y
                    y = (y * y + c) % n
                    d5 = x - y
                    y = (y * y + c) % n
                    d6 = x - y
                    y = (y * y + c) % n
                    d7 = x - y
                    y = (y * y + c) % n
                    q = q * d1 * d2 * d3 * d4 * d5 * d6 * d7 * (x - y) % n
                    lim -= 8
                while lim:
                    y = (y * y + c) % n
                    q = (q * (x - y)) % n
                    lim -= 1
                g = gcd(q, n)
                k += m
            r <<= 1
        if g == n:
            # Backtrack one step at a time.
            g = 1
            while g == 1:
                ys = (ys * ys + c) % n
                g = gcd(x - ys, n)
        if g != n:
            return g
        c += 1


def _factor_into(n, out):
    """Multiply prime-power sigma factors of n into out list [sigma]."""
    if n == 1:
        return
    if _is_prime(n):
        out[0] *= n + 1
        return
    r = isqrt(n)
    if r * r == n:
        # sigma(p^(2e)) etc: factor root, then square exponents.
        sub = {}
        _collect(r, sub)
        for p, e in sub.items():
            e2 = 2 * e
            out[0] *= (pow(p, e2 + 1) - 1) // (p - 1)
        return
    d = _pollard(n)
    _factor_coprime(d, n // d, out)


def _collect(n, acc):
    if n == 1:
        return
    if _is_prime(n):
        acc[n] = acc.get(n, 0) + 1
        return
    r = isqrt(n)
    if r * r == n:
        sub = {}
        _collect(r, sub)
        for p, e in sub.items():
            acc[p] = acc.get(p, 0) + 2 * e
        return
    d = _pollard(n)
    _collect(d, acc)
    _collect(n // d, acc)


def _factor_coprime(a, b, out):
    # a and b may share primes (prime powers split by rho): collect exponents
    # jointly to avoid double-counting sigma for a shared prime.
    if gcd(a, b) == 1:
        _factor_into(a, out)
        _factor_into(b, out)
    else:
        acc = {}
        _collect(a, acc)
        _collect(b, acc)
        for p, e in acc.items():
            out[0] *= (pow(p, e + 1) - 1) // (p - 1)


def sigma(x):
    if x == 1:
        return 1
    n = x
    result = 1
    for p in _SMALL:
        if p * p > n:
            break
        if n % p == 0:
            e = 0
            while n % p == 0:
                n //= p
                e += 1
            result *= (pow(p, e + 1) - 1) // (p - 1)
            if n == 1:
                return result
    if n == 1:
        return result
    out = [result]
    _factor_into(n, out)
    return out[0]


def main():
    in_dir = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    names = [f for f in os.listdir(in_dir) if f.endswith(".in")]
    for name in names:
        with open(os.path.join(in_dir, name), "rb") as fh:
            data = fh.read().split()
        if not data:
            continue
        count = int(data[0])
        cache = {}
        lines = []
        for tok in data[1 : 1 + count]:
            x = int(tok)
            v = cache.get(x)
            if v is None:
                v = sigma(x)
                cache[x] = v
            lines.append(str(v))
        os.makedirs(out_dir, exist_ok=True)
        out_name = name[:-3] + ".out"
        with open(os.path.join(out_dir, out_name), "w") as fh:
            fh.write("\n".join(lines))
            if lines:
                fh.write("\n")


if __name__ == "__main__":
    main()
