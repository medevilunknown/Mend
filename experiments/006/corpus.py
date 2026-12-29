"""Text made for the experiment. Every run makes the same."""
import random


def jobs(first, count, seed):
    """Records about jobs, in the pattern of the historical experiment."""
    pick = random.Random(seed)
    return ''.join(f'job {n} on node {n % 7} reports {pick.choice(["ready", "busy", "idle"])}\n'
                   for n in range(first, first + count)).encode()


def events(count, seed):
    """Another kind of text, with words that the records about jobs do not have."""
    pick = random.Random(seed)
    lines = []
    for n in range(count):
        kind = pick.choice(['video', 'audio'])
        what = {'video': ['frame dropped', 'keyframe written', 'scene changed'],
                'audio': ['level clipped', 'silence began', 'channel muted']}[kind]
        lines.append(f'{kind} event: {pick.choice(what)} at {n * 40} ms\n')
    return ''.join(lines).encode()


def settings(count, seed):
    """A third kind of text, which plays no part in choosing anything."""
    pick = random.Random(seed)
    names = ['max_depth', 'use_cache', 'timeout', 'log_level', 'retry_limit']
    return ''.join(f'{pick.choice(names)} = {pick.randrange(1000)};\n' for _ in range(count)).encode()


TRAINING = jobs(0, 30_000, 1)
# The first two are for choosing how the mixture adapts. Results come only from the last three.
VALIDATION = {'jobs': jobs(30_000, 3_000, 2), 'events': events(2_000, 3)}
TEST = {'jobs': jobs(33_000, 3_000, 4), 'events': events(2_000, 5), 'settings': settings(4_000, 6)}
