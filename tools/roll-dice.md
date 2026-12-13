---
name: roll-dice
description: Rolls dice and returns each result.
enabled: true
parameters:
  type: object
  properties:
    sides:
      type: integer
      minimum: 2
    count:
      type: integer
      minimum: 1
      maximum: 20
    seed:
      type: integer
      description: Any number; change it for different rolls.
allowed_hosts: []
test_args:
  sides: 20
  count: 3
---
async def main(sides: int = 6, count: int = 1, seed: int = 7):
    # A small linear generator, because the sandbox has no random module.
    rolls = []
    for _ in range(count):
        seed = (seed * 1103515245 + 12345) % 2147483648
        rolls.append(seed // 65536 % sides + 1)
    return rolls
