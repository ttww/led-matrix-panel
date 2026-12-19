"""Deterministic shuffled queues shared by Gallery and Text Ticker."""

from random import Random

DRAW_BLOCK_SIZE = 65_536


def shuffle_schedule(seed, items, *, complete_rounds=False):
    """Record a long sequence of queue draws and its effect on the queue order."""
    rng = Random(seed)
    items = list(items)
    rng.shuffle(items)
    window = min(10, max(1, len(items) // 2))
    queue = list(range(len(items)))
    draws = []
    count = DRAW_BLOCK_SIZE
    if complete_rounds:
        # Keep the block boundary between rounds so the permutation carries over cleanly.
        count = max(1, count // len(items)) * len(items)
    for slot in range(count):
        # At the end of a complete round, only draw from the remaining unseen entries.
        available = min(window, len(items) - slot % len(items)) if complete_rounds else window
        chosen = queue.pop(rng.randrange(available))
        draws.append(chosen)
        queue.append(chosen)
    return tuple(items), tuple(draws), tuple(queue)


def shuffled_item(schedule, slot):
    """Look up a draw without mutating the queue, including for preview and prefetch."""
    items, draws, permutation = schedule
    block, offset = divmod(slot, len(draws))
    # Repeat the draw positions, carrying the queue forward across blocks.
    # Follow just this position's cycle to skip directly to any slot.
    index = draws[offset]
    cycle = [index]
    while permutation[cycle[-1]] != index:
        cycle.append(permutation[cycle[-1]])
    return items[cycle[block % len(cycle)]]
