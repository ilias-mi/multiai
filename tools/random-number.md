---
name: random-number
description: Returns a random whole number between 1 and 99 inclusive.
enabled: true
parameters:
  type: object
  properties:
    seed:
      type: integer
      description: Optional seed for a repeatable result.
  required: []
allowed_hosts: []
test_args:
  seed: 42
---
import random

async def main(seed=None):
    rng = random.Random(seed) if seed is not None else random.Random()
    return rng.randint(1, 99)
