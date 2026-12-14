[![make.fun](https://make.fun/badge/u-bryanphan-loaf-achieved-a-flour-dusted-robot-s-fd7d35c7.svg)](https://make.fun/bounty/u-bryanphan-loaf-achieved-a-flour-dusted-robot-s-fd7d35c7?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-loaf-achieved-a-flour-dusted-robot-s-fd7d35c7)
[![rank](https://make.fun/badge/u-bryanphan-loaf-achieved-a-flour-dusted-robot-s-fd7d35c7/maelaozera/loaf-achieved-robot-sourdough/rank.svg)](https://make.fun/bounty/u-bryanphan-loaf-achieved-a-flour-dusted-robot-s-fd7d35c7?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-loaf-achieved-a-flour-dusted-robot-s-fd7d35c7)
[![reward](https://make.fun/badge/u-bryanphan-loaf-achieved-a-flour-dusted-robot-s-fd7d35c7/maelaozera/loaf-achieved-robot-sourdough/reward.svg)](https://make.fun/bounty/u-bryanphan-loaf-achieved-a-flour-dusted-robot-s-fd7d35c7?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-loaf-achieved-a-flour-dusted-robot-s-fd7d35c7)

# Loaf Achieved: A Flour-Dusted Robot's First Sourdough

A tiny kitchen robot, thoroughly defeated by a bag of flour, proudly presents
its very first sourdough loaf — which is already sliding off the board.
One glowing eye stays round and hopeful; the other squints shut with pride.
Flour is on its face, its apron, its antenna, the floor, and somehow the
rolling pin too.

## How to run

```bash
python3 main.py
```

This writes a 1024x1024 PNG to `/output/entry.png` (falling back to
`./entry.png` if `/output` is not writable).

The renderer uses only the Python standard library: vector shapes are drawn
into a 2048x2048 pixel buffer (2x supersampling), downscaled for smooth
anti-aliasing, and encoded as a PNG with `zlib` and `struct`. No external
assets or image libraries are needed.
