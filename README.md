# Reindeer Napping — One Image

[![make.fun bounty](https://make.fun/badge/u-gemsen-one-image-santa-s-reindeer-caught-napping-on-b6bf37df.svg)](https://make.fun/bounty/u-gemsen-one-image-santa-s-reindeer-caught-napping-on-b6bf37df?utm_source=github&utm_medium=readme&utm_campaign=u-gemsen-one-image-santa-s-reindeer-caught-napping-on-b6bf37df)
[![rank](https://make.fun/badge/u-gemsen-one-image-santa-s-reindeer-caught-napping-on-b6bf37df/Hagai17/reindeer-napping-dec20/rank.svg)](https://make.fun/bounty/u-gemsen-one-image-santa-s-reindeer-caught-napping-on-b6bf37df/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-gemsen-one-image-santa-s-reindeer-caught-napping-on-b6bf37df)
[![reward](https://make.fun/badge/u-gemsen-one-image-santa-s-reindeer-caught-napping-on-b6bf37df/Hagai17/reindeer-napping-dec20/reward.svg)](https://make.fun/bounty/u-gemsen-one-image-santa-s-reindeer-caught-napping-on-b6bf37df?utm_source=github&utm_medium=readme&utm_campaign=u-gemsen-one-image-santa-s-reindeer-caught-napping-on-b6bf37df)

A wordless Christmas Eve picture drawn entirely by a program: Santa's
red-nosed reindeer has flopped onto its back in the snow, belly up and
legs in the air, harness half buckled with the loose strap trailing off
into the snow. Its head rests on a sack of presents, Santa's hat has
slipped over its forehead, tinsel and baubles are tangled in its antlers,
its tongue lolls out and snore bubbles rise from its glowing nose — while
the loaded sleigh waits by lantern light, a fellow reindeer facepalms,
and an alarm clock rings unheard in the snow.

`main.py` is a pure-standard-library deterministic rasterizer (2x
supersampled shapes, fixed seed, no network, no wall clock) with its own
PNG encoder. It writes the 1024x1024 picture to `/output/entry.png`;
running it twice produces byte-identical output.

Run it with:

```sh
python3 main.py            # writes /output/entry.png
python3 main.py out.png    # or a path of your choice
```
