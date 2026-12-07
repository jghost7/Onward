-- DRAFT Dustwallow Marsh (Horde) generated 2026-11-26 by tools/draft_guide.py
-- from Questie's Forever database (GPL-3.0). The order is computed, not played:
-- play it with /ow rec running and fix what feels wrong. Coordinates are spawn medoids.
Onward:RegisterGuide{
  id = "dustwallow-marsh-h-2", title = "Dustwallow Marsh (53-60)", faction = "Horde", zone = "Dustwallow Marsh",
  levels = { 53, 60 },
  steps = [[
accept 95284 |npc Nazeer Bloodpike |at 1445 35.2,30.7 |group elite |lvl 48  -- The Elite of the Elite (53)
turnin 95284 |npc Sergeant Ulka |at 1445 70.3,18.9 |group elite  -- The Elite of the Elite (53)
accept 95285 |npc Sergeant Ulka |at 1445 70.3,18.9 |group chain |lvl 48 |preany 95284  -- Right Place, Wrong Time (53)
complete 95285 |group chain  -- Right Place, Wrong Time (53)
turnin 95285 |npc Sergeant Ulka |at 1445 70.3,18.9 |group chain  -- Right Place, Wrong Time (53)
accept 95309 |npc Sergeant Ulka |at 1445 70.3,18.9 |group dungeon |lvl 48 |preany 95285  -- No Orc Left Behind (53)
accept 96332 |npc Sergeant Ulka |at 1445 70.3,18.9 |group dungeon |lvl 48 |preany 95285  -- A Little Payback (53)
accept 96334 |npc Sergeant Ulka |at 1445 70.3,18.9 |value mid |group dungeon |lvl 48 |preany 95285  -- Blood Red Bandanas (53)
complete 96332 |at 1445 75.7,18.5 |mobs Strashaz Hydra;Strashaz Serpent Guard;Strashaz Myrmidon;Strashaz Siren |group dungeon  -- A Little Payback (53)
turnin 96332 |npc Sergeant Ulka |at 1445 70.3,18.9 |group dungeon  -- A Little Payback (53)
complete 95309 |group dungeon  -- No Orc Left Behind (53)
turnin 95309 |group dungeon  -- No Orc Left Behind (53)
complete 96334 |value mid |group dungeon  -- Blood Red Bandanas (53)
turnin 96334 |npc Eitrigg |at 1454 34.3,39.4 |value mid |group dungeon  -- Blood Red Bandanas (53)
accept 95283 |npc Eitrigg |at 1454 34.3,39.4 |lvl 48  -- The Missing Kor'kron (53)
turnin 95283 |npc Nazeer Bloodpike |at 1445 35.2,30.7  -- The Missing Kor'kron (53)
]]}
