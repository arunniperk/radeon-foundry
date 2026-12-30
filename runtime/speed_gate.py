"""Screen matching Adventure/SQLite runs before committing to endurance tests."""
import math
import sys


def screen(a, b, c, d):
    if not all(math.isfinite(x) and x > 0 for x in (a, b, c, d)):
        raise ValueError('Need four positive finite decode rates')
    control = 2*a*b / (a+b)
    candidate = 2*c*d / (c+d)
    return control, candidate, 100*(candidate/control-1), candidate*20 >= control*21


if __name__ == '__main__':
    base, trial, gain, proceed = screen(*map(float, sys.argv[1:]))
    print(f'{base:.2f} -> {trial:.2f} tok/s ({gain:+.2f}%)')
    sys.exit(0 if proceed else 1)
