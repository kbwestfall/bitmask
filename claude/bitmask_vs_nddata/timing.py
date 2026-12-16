"""
Time flag selection on a CCD-sized mask with :class:`bitmask.BitMask` and with
:func:`astropy.nddata.bitmask.bitfield_to_boolean_mask`.

The mask is a 4096 x 4096 ``uint8`` array of random values from a seeded
generator, so every bit is set in about half the pixels.  Each expression is
run several times and the best time is reported, which is the least affected
by other activity on the machine.

Prints the versions used and a Markdown table.  Run with
``uv run python claude/bitmask_vs_nddata/timing.py``.  The numbers depend on
the machine; they are a snapshot, not a benchmark.
"""

import platform
import timeit

import numpy as np
from masks import ImageBitMask, ImageDQ

import astropy
import bitmask
from astropy.nddata.bitmask import bitfield_to_boolean_mask


def timing_tasks():
    """
    Return the expressions timed in ``bitmask_vs_nddata.md``.

    Returns
    -------
    list
        One tuple per task: a description, the ``bitmask`` expression and the
        ``astropy`` expression, each evaluated with ``m`` bound to the mask
        array and ``mask`` to the same array wrapped in an ``ImageBitMask``.
    """
    return [
        ("Any flag set", "ImageBitMask.flagged(m)", "bitfield_to_boolean_mask(m)"),
        (
            "One flag (`SATURATED`)",
            "ImageBitMask.flagged(m, flag='SATURATED')",
            "bitfield_to_boolean_mask(m, ignore_flags='~SATURATED', flag_name_map=ImageDQ)",
        ),
        (
            "One flag, by attribute",
            "np.asarray(mask.SATURATED)",
            "bitfield_to_boolean_mask(m, ignore_flags='~SATURATED', flag_name_map=ImageDQ)",
        ),
        (
            "Two flags",
            "ImageBitMask.flagged(m, flag=['SATURATED', 'COSMICRAY'])",
            (
                "bitfield_to_boolean_mask(m, ignore_flags='~(SATURATED,COSMICRAY)', "
                "flag_name_map=ImageDQ)"
            ),
        ),
        (
            "Any flag except `USER`",
            "ImageBitMask.flagged(m, flag=ImageBitMask.any_of().without('USER'))",
            "bitfield_to_boolean_mask(m, ignore_flags='USER', flag_name_map=ImageDQ)",
        ),
        (
            "Set `USER` everywhere",
            "ImageBitMask.turn_on(m, 'USER')",
            "m | np.uint8(ImageDQ.USER)",
        ),
    ]


def _best_time(expression, namespace, number=5, repeat=7):
    """
    Return the best time per call of an expression, in milliseconds.

    Parameters
    ----------
    expression : str
        The expression to time.
    namespace : dict
        The globals to evaluate it with.
    number : int, optional
        Calls per timing.
    repeat : int, optional
        Number of timings; the fastest is used.

    Returns
    -------
    float
        Milliseconds per call.
    """
    times = timeit.repeat(expression, globals=namespace, number=number, repeat=repeat)
    return 1e3 * min(times) / number


def main():
    """
    Time each task both ways and print the versions and the table.
    """
    rng = np.random.default_rng(seed=8675309)
    m = rng.integers(0, ImageBitMask.max_value + 1, size=(4096, 4096), dtype=np.uint8)
    namespace = {
        "np": np,
        "m": m,
        "mask": ImageBitMask(m),
        "ImageBitMask": ImageBitMask,
        "ImageDQ": ImageDQ,
        "bitfield_to_boolean_mask": bitfield_to_boolean_mask,
    }
    print(
        f"Python {platform.python_version()}, numpy {np.__version__}, "
        f"astropy {astropy.__version__}, bitmask {bitmask.__version__}, "
        f"{platform.machine()} {platform.system()}"
    )
    print()
    print("| Task | `bitmask` (ms) | `astropy` (ms) | `bitmask` / `astropy` |")
    print("|---|---:|---:|---:|")
    for task, ours, theirs in timing_tasks():
        ours_ms = _best_time(ours, namespace)
        theirs_ms = _best_time(theirs, namespace)
        print(
            f"| {task} | {ours_ms:.1f} | {theirs_ms:.1f} | {ours_ms / theirs_ms:.1f} |"
        )


if __name__ == "__main__":
    main()
