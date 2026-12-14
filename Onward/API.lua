-- Public integration API (_G.Onward.API) for external navigation / routing addons (e.g. AWP).
-- Lets another addon subscribe to Onward's effective guide destination while Onward continues
-- advancing steps, running proximity checks, and learning flight networks, and yields Onward's
-- own Blizzard/TomTom waypoint writes, supertracking, taxi marking/auto-flight, and optionally
-- Onward's nav arrow.
local _, W = ...
local API = { version = 1 }
W.API = API

local CAPS = { "waypoints", "supertrack", "flight", "arrow" }
local handoffs = {}   -- [owner] = { waypoints=, supertrack=, flight=, arrow= }
local yielded = { waypoints = false, supertrack = false, flight = false, arrow = false }
local listeners = {}
local lastSig
local spotTicker

local function recomputeYields()
    local prev = {}
    for _, k in ipairs(CAPS) do prev[k] = yielded[k] yielded[k] = false end
    for _, opts in pairs(handoffs) do
        for _, k in ipairs(CAPS) do
            if opts[k] then yielded[k] = true end
        end
    end
    return prev
end

function API.IsYielded(cap)
    return yielded[cap] and true or false
end

-- Claim or release navigation handoff for `owner` (addon name string).
-- `opts`: table with booleans { waypoints, supertrack, flight, arrow }, or `true` for
-- { waypoints = true, supertrack = true, flight = true }, or `nil` / `false` to release.
function API.SetNavHandoff(owner, opts)
    if type(owner) ~= "string" or owner == "" then return false end
    if opts == true then
        handoffs[owner] = { waypoints = true, supertrack = true, flight = true, arrow = false }
    elseif type(opts) == "table" then
        local entry = {}
        local any = false
        for _, k in ipairs(CAPS) do
            if opts[k] then entry[k] = true any = true end
        end
        handoffs[owner] = any and entry or nil
    else
        handoffs[owner] = nil
    end

    local prev = recomputeYields()
    if yielded.waypoints and not prev.waypoints and W.Waypoint and W.Waypoint.ReleasePins then
        W.Waypoint:ReleasePins()
    end
    if yielded.flight and not prev.flight and W.Travel and W.Travel.ClearMark then
        W.Travel.ClearMark()
    end
    if (prev.waypoints and not yielded.waypoints) or (prev.supertrack and not yielded.supertrack) then
        if W.Waypoint and W.Waypoint.Update then W.Waypoint:Update() end
    end
    W:Fire("WF_HANDOFF_CHANGED", owner)
    return true
end

function API.GetNavHandoff(owner)
    if owner ~= nil then
        local o = handoffs[owner]
        if not o then return nil end
        return { waypoints = o.waypoints or false, supertrack = o.supertrack or false,
                 flight = o.flight or false, arrow = o.arrow or false }
    end
    local owners = {}
    for name in pairs(handoffs) do owners[#owners + 1] = name end
    table.sort(owners)
    return {
        waypoints = yielded.waypoints,
        supertrack = yielded.supertrack,
        flight = yielded.flight,
        arrow = yielded.arrow,
        owners = owners,
    }
end

-- Effective destination for the active guide step (or corpse run), independent of Onward's own
-- cross-continent boat/zeppelin or flight-advice intermediate legs.
-- Returns nil when there is no active guide/step and no corpse target.
function API.GetDestination()
    local WP, G, T = W.Waypoint, W.Guide, W.Travel
    local g = G and G:Active()
    local step = G and G:Current()
    local idx = G and G.index or nil

    local body = WP and WP:CorpseTarget()
    if body then
        return {
            map = body.map,
            x = body.x,
            y = body.y,
            xNorm = body.x and (body.x / 100) or nil,
            yNorm = body.y and (body.y / 100) or nil,
            continent = body.cont,
            worldX = body.wx,
            worldY = body.wy,
            title = body.label,
            name = nil,
            verb = "corpse",
            questId = step and step.quest or nil,
            guideId = g and g.id or nil,
            guideTitle = g and g.title or nil,
            stepIndex = idx,
            pickup = false,
            corpse = true,
            isSpot = false,
            noCoords = not (body.map and body.x and body.y),
            source = "Onward",
        }
    end

    if not step then return nil end

    local cur = WP and WP:Current()
    local map, x, y, name, isSpot = nil, nil, nil, step.npc, false
    local title = (cur and cur.title) or (W.UI and W.UI.StepText and W.UI.StepText(step)) or step.verb
    local pickup = (cur and cur.pickup) and true or false

    if cur and cur.step == step then
        -- When cross-continent, publish the true step destination rather than Onward's dock leg
        -- unless a live local objective spot on the player's continent is active.
        local spot = (step.verb == "complete" and not cur.pickup and WP and WP.EffectiveSpot) and WP:EffectiveSpot() or nil
        if spot and spot.map and spot.x and spot.y then
            map, x, y = spot.map, spot.x, spot.y
            name = spot.name or cur.name
            isSpot = true
        elseif cur.dest and cur.dest.map and cur.dest.x and cur.dest.y then
            map, x, y = cur.dest.map, cur.dest.x, cur.dest.y
            name = cur.dest.name or step.npc or cur.name
        elseif step.verb == "fly" and step.at and step.at.map and step.at.x and step.at.y then
            map, x, y = step.at.map, step.at.x, step.at.y
            name = step.npc or cur.name
        else
            map, x, y = cur.map, cur.x, cur.y
            name = cur.name
        end
    end

    local cont, wx, wy
    if map and x and y and T and T.World then
        cont, wx, wy = T.World(map, x, y)
    end

    return {
        map = map,
        x = x,
        y = y,
        xNorm = x and (x / 100) or nil,
        yNorm = y and (y / 100) or nil,
        continent = cont,
        worldX = wx,
        worldY = wy,
        title = title,
        name = name,
        verb = step.verb,
        questId = step.quest,
        guideId = g and g.id or nil,
        guideTitle = g and g.title or nil,
        stepIndex = idx,
        pickup = pickup,
        corpse = false,
        isSpot = isSpot,
        noCoords = not (map and x and y),
        source = "Onward",
    }
end

local function destSignature(d)
    if not d then return "nil" end
    return table.concat({
        tostring(d.guideId or ""),
        tostring(d.stepIndex or ""),
        tostring(d.verb or ""),
        tostring(d.questId or ""),
        tostring(d.map or ""),
        d.x and string.format("%.2f", d.x) or "",
        d.y and string.format("%.2f", d.y) or "",
        tostring(d.title or ""),
        d.pickup and "1" or "0",
        d.corpse and "1" or "0",
        d.isSpot and "1" or "0",
    }, "|")
end

local function syncSpotTicker()
    local cur = W.Waypoint and W.Waypoint:Current()
    local want = #listeners > 0 and cur and cur.step and cur.step.verb == "complete"
    if want and not spotTicker then
        spotTicker = C_Timer.NewTicker(2, function() API._NotifyIfChanged() end)
    elseif not want and spotTicker then
        spotTicker:Cancel()
        spotTicker = nil
    end
end

function API._NotifyIfChanged(force)
    syncSpotTicker()
    if #listeners == 0 then
        lastSig = nil
        return
    end
    local dest = API.GetDestination()
    local sig = destSignature(dest)
    if not force and sig == lastSig then return end
    lastSig = sig
    -- Snapshot listener list in case a callback unsubscribes during dispatch.
    local snap = {}
    for i = 1, #listeners do snap[i] = listeners[i] end
    for i = 1, #snap do
        local ok, err = pcall(snap[i], dest)
        if not ok then geterrorhandler()(err) end
    end
end

-- Subscribe to destination changes. Returns an unsubscribe function.
function API.OnDestinationChanged(fn)
    if type(fn) ~= "function" then return function() end end
    listeners[#listeners + 1] = fn
    syncSpotTicker()
    return function()
        for i = #listeners, 1, -1 do
            if listeners[i] == fn then table.remove(listeners, i) break end
        end
        syncSpotTicker()
    end
end

W:On("WF_TARGET_CHANGED", function() API._NotifyIfChanged() end)
W:On("WF_STEP_CHANGED", function() API._NotifyIfChanged() end)
W:On("WF_GUIDE_CHANGED", function() API._NotifyIfChanged() end)
W:On("WF_UPDATED", function() API._NotifyIfChanged() end)
