-- DRAFT Mulgore (Horde) generated 2026-11-22 by tools/draft_guide.py
-- from Questie's Forever database (GPL-3.0). The order is computed, not played:
-- play it with /ow rec running and fix what feels wrong. Coordinates are spawn medoids.
Onward:RegisterGuide{
  id = "mulgore-h-2", title = "Mulgore (58-60)", faction = "Horde", zone = "Mulgore",
  levels = { 58, 60 },
  steps = [[
accept 97198 |npc Muln Earthfury |at 1412 33.4,22.6 |group dungeon |lvl 52  -- Blackmaw Magic (59)
accept 98477 |npc Nuara Tremorhoof |at 1412 33.6,22.5 |value mid |group elite |lvl 48  -- Unstable Magic (60)
complete 97198 |group dungeon  -- Blackmaw Magic (59)
turnin 97198 |npc Muln Earthfury |at 1412 33.4,22.6 |group dungeon  -- Blackmaw Magic (59)
complete 98477 |item 281371 |value mid |group elite  -- Unstable Magic (60)
turnin 98477 |npc Nuara Tremorhoof |at 1412 33.6,22.5 |value mid |group elite  -- Unstable Magic (60)
accept 98476 |npc Nuara Tremorhoof |at 1412 33.6,22.5 |value mid |group chain |lvl 48 |preany 98477  -- More Unstable Magic (58)
complete 98476 |value mid |group chain  -- More Unstable Magic (58)
turnin 98476 |npc Nuara Tremorhoof |at 1412 33.6,22.5 |value mid |group chain  -- More Unstable Magic (58)
]]}

-- Not routed (far above the zone's level range, or no reachable path):
--   96241  Talkin' bout Toxins, Mon (29)
--   96259  Defending the Dead (29)
--   96260  Stronger than Steel (29)
--   96261  The Broodmother (30)
--   96294  A Darker Truth (30)
--   96774  Ancient Gurubashi Idol (40)
--   96982  Your First Riding Kodo (40)
--   97204  Learning to Ride (40)
