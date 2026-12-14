-- Nav arrow: a rotating on-screen arrow for the current target, with distance and arrival time.
-- Turns green when you face the target, amber off to the side, red behind you; switches to a
-- check ring on arrival. Points at a flight master when flying beats running (Travel advice).
-- Drag to move (unless locked); right-click for quick options.
local _, W = ...
local A = {}
W.Arrow = A

local T, WP = W.Travel, W.Waypoint
local MEDIA = "Interface\\AddOns\\Onward\\media\\"
local FONT = STANDARD_TEXT_FONT or "Fonts\\FRIZQT__.TTF"
local TAU = math.pi * 2

local f = CreateFrame("Frame", "OnwardArrow", UIParent)
f:SetSize(196, 124)
f:SetClampedToScreen(true)
f:SetMovable(true)
f:EnableMouse(true)
f:RegisterForDrag("LeftButton")
f:SetFrameStrata("MEDIUM")
f:Hide()

local arrow = f:CreateTexture(nil, "ARTWORK")
arrow:SetTexture(MEDIA .. "arrow")
arrow:SetSize(64, 64)
arrow:SetPoint("TOP", 0, -2)

local ring = f:CreateTexture(nil, "ARTWORK")
ring:SetTexture(MEDIA .. "arrive")
ring:SetSize(54, 54)
ring:SetPoint("CENTER", arrow)
ring:SetVertexColor(0.40, 0.85, 0.45)
ring:Hide()

-- arrival: one soft ring pulses out from the check as it appears (Anim)
local pulse = f:CreateTexture(nil, "ARTWORK", nil, -1)
pulse:SetTexture(MEDIA .. "ring")
if pulse.SetBlendMode then pulse:SetBlendMode("ADD") end
pulse:SetPoint("CENTER", arrow)
pulse:Hide()
local arrivedKey, wasArrived
function A.PlayArrive()
    return W.Anim.Play("arrive", 0.7, function(t)
        local e = W.Anim.EaseOut(t)
        pulse:SetSize(44 + 70 * e, 44 + 70 * e)
        pulse:SetVertexColor(0.40, 0.85, 0.45, 0.7 * (1 - e))
        pulse:SetShown(t < 1)
    end)
end
A.pulse = pulse

-- centered status medallion shown in place of the rotating arrow when there is no bearing
-- (use Hearthstone, other continent, or cross-continent boat/zeppelin)
local statusBg = f:CreateTexture(nil, "ARTWORK", nil, 0)
statusBg:SetTexture(MEDIA .. "circle")
statusBg:SetSize(52, 52)
statusBg:SetPoint("CENTER", arrow)
statusBg:SetVertexColor(0.05, 0.06, 0.08, 0.86)
statusBg:Hide()
local statusRim = f:CreateTexture(nil, "ARTWORK", nil, 1)
statusRim:SetTexture(MEDIA .. "ring")
statusRim:SetSize(54, 54)
statusRim:SetPoint("CENTER", arrow)
statusRim:Hide()
local statusIcon = f:CreateTexture(nil, "OVERLAY", nil, 1)
statusIcon:SetSize(30, 30)
statusIcon:SetPoint("CENTER", arrow)
statusIcon:Hide()

-- contextual mode badge tucked at bottom-right of the rotating arrow (flight, boat/zep, corpse)
local modeBg = f:CreateTexture(nil, "OVERLAY", nil, 0)
modeBg:SetTexture(MEDIA .. "circle")
modeBg:SetSize(20, 20)
modeBg:SetPoint("BOTTOMRIGHT", arrow, "BOTTOMRIGHT", 2, 2)
modeBg:SetVertexColor(0.05, 0.06, 0.08, 0.9)
modeBg:Hide()
local modeIcon = f:CreateTexture(nil, "OVERLAY", nil, 1)
modeIcon:SetSize(13, 13)
modeIcon:SetPoint("CENTER", modeBg)
modeIcon:Hide()

local function hideModeBadge()
    modeBg:Hide()
    modeIcon:Hide()
end

local function showStatus(icon, r, g, b, rimAlpha)
    arrow:Hide()
    ring:Hide()
    hideModeBadge()
    statusRim:SetVertexColor(r, g, b, rimAlpha or 0.65)
    statusIcon:SetTexture(MEDIA .. icon)
    statusIcon:SetVertexColor(r, g, b, 1)
    statusBg:Show()
    statusRim:Show()
    statusIcon:Show()
end

local function hideStatus()
    statusBg:Hide()
    statusRim:Hide()
    statusIcon:Hide()
end

-- Interactive Hearthstone overlay for the centered hearth medallion: left-click uses your
-- Hearthstone (item:6948), right-click opens the arrow quick menu. Parented to UIParent
-- (not `f`) and only shown/hidden/moved out of combat so `OnwardArrow` never taints.
local HEARTH_ITEM = 6948
_G["BINDING_NAME_CLICK OnwardHearthButton:LeftButton"] = "Use Hearthstone"
local hearthBtn = CreateFrame("Button", "OnwardHearthButton", UIParent, "SecureActionButtonTemplate")
hearthBtn:SetSize(54, 54)
hearthBtn:SetFrameStrata("HIGH")
hearthBtn:SetAttribute("type1", "item")
hearthBtn:SetAttribute("item1", "item:" .. HEARTH_ITEM)
hearthBtn:Hide()
local hearthHover = hearthBtn:CreateTexture(nil, "HIGHLIGHT")
hearthHover:SetTexture(MEDIA .. "circle")
hearthHover:SetAllPoints()
hearthHover:SetVertexColor(1, 1, 1, 0.16)
local hearthActive, hearthDragging, hearthPending, hearthHovered = false, false, false, false
local lastHearthX, lastHearthY, lastHearthScale

local function registerHearthClicks()
    if InCombatLockdown and InCombatLockdown() then return end
    local down = GetCVarBool and GetCVarBool("ActionButtonUseKeyDown")
    hearthBtn:RegisterForClicks(down and "LeftButtonDown" or "LeftButtonUp", "RightButtonUp")
end
registerHearthClicks()

hearthBtn:SetScript("PostClick", function(_, button)
    if button == "RightButton" then A:ShowMenu() end
end)
hearthBtn:SetScript("OnEnter", function(self)
    hearthHovered = true
    local acc = W.Skin.ACCENT
    statusRim:SetVertexColor(acc[1], acc[2], acc[3], 1)
    GameTooltip:SetOwner(self, "ANCHOR_BOTTOM")
    if GameTooltip.SetItemByID then
        GameTooltip:SetItemByID(HEARTH_ITEM)
    else
        GameTooltip:AddLine("Hearthstone")
    end
    local bind = W.Hearth and W.Hearth:BindName()
    if bind then GameTooltip:AddLine("Hearth to " .. bind, 0.93, 0.94, 0.96) end
    GameTooltip:AddLine("Click to cast Hearthstone  ·  Right-click for menu", 0.7, 0.7, 0.7)
    GameTooltip:Show()
end)
hearthBtn:SetScript("OnLeave", function()
    hearthHovered = false
    local acc = W.Skin.ACCENT
    statusRim:SetVertexColor(acc[1], acc[2], acc[3], 0.65)
    GameTooltip:Hide()
end)

local function syncHearth(forcePos)
    local want = hearthActive and not hearthDragging and f:IsShown()
        and W.Hearth and W.Hearth:Ready() and W.Hearth:Home() ~= nil
    if InCombatLockdown and InCombatLockdown() then
        if (want and true or false) ~= hearthBtn:IsShown() or forcePos then
            hearthPending = true
        end
        return
    end
    hearthPending = false
    if not want then
        hearthHovered = false
        if hearthBtn:IsShown() then hearthBtn:Hide() end
        lastHearthX, lastHearthY, lastHearthScale = nil, nil, nil
        return
    end
    local cx, cy = arrow:GetCenter()
    if not (cx and cy) then
        hearthHovered = false
        if hearthBtn:IsShown() then hearthBtn:Hide() end
        return
    end
    local uScale = UIParent:GetEffectiveScale()
    local fScale = f:GetEffectiveScale()
    local scale = (uScale and uScale > 0 and fScale and fScale > 0) and (fScale / uScale) or 1
    if forcePos or not hearthBtn:IsShown()
       or lastHearthX ~= cx or lastHearthY ~= cy or lastHearthScale ~= scale then
        hearthBtn:SetScale(scale)
        hearthBtn:ClearAllPoints()
        hearthBtn:SetPoint("CENTER", UIParent, "BOTTOMLEFT", cx, cy)
        lastHearthX, lastHearthY, lastHearthScale = cx, cy, scale
    end
    if not hearthBtn:IsShown() then hearthBtn:Show() end
end

local function updateModeBadge(tgt)
    local icon, r, g, b
    if tgt.corpse then
        icon, r, g, b = "complete", 1.00, 0.42, 0.38
    elseif tgt.hearth then
        icon, r, g, b = "hearth", W.Skin.ACCENT[1], W.Skin.ACCENT[2], W.Skin.ACCENT[3]
    elseif tgt.flight then
        icon, r, g, b = "fly", 0.75, 0.60, 1.00
    elseif tgt.crossing then
        icon, r, g, b = "boat", 0.75, 0.60, 1.00
    elseif tgt.cross or tgt.route then
        icon, r, g, b = "nav", 0.75, 0.60, 1.00
    end
    if icon then
        modeIcon:SetTexture(MEDIA .. icon)
        modeIcon:SetVertexColor(r, g, b, 1)
        modeBg:Show()
        modeIcon:Show()
    else
        hideModeBadge()
    end
end

-- the readout under the arrow: no box, just text with a firm shadow over a soft dark fade that
-- keeps it readable on bright ground. Width adapts to long titles and wraps cleanly up to 2 lines.
local pill = CreateFrame("Frame", nil, f)
pill:SetSize(210, 54)
pill:SetPoint("TOP", arrow, "BOTTOM", 0, -2)
local fade = pill:CreateTexture(nil, "BACKGROUND")
fade:SetTexture(MEDIA .. "text_fade")
fade:SetPoint("TOPLEFT", -26, 8)
fade:SetPoint("BOTTOMRIGHT", 26, -8)

local texts = {}
local function text(size, r, g, b, font, wrap)
    local t = pill:CreateFontString(nil, "OVERLAY")
    t.baseSize, t.kind = size, font and "head" or "body"
    W.Skin.Font(t, size, t.kind)
    t:SetShadowColor(0, 0, 0, 1)
    t:SetShadowOffset(1, -1)
    t:SetTextColor(r, g, b)
    t:SetWidth(200)
    t:SetWordWrap(wrap and true or false)
    if wrap and t.SetMaxLines then t:SetMaxLines(2) end
    texts[#texts + 1] = t
    return t
end
local dist = text(15, 1, 1, 1, FONT, false)
dist:SetPoint("TOP", pill, "TOP", 0, -7)
local label = text(12, 0.93, 0.94, 0.96, nil, true)
label:SetPoint("TOP", dist, "BOTTOM", 0, -3)
local sub = text(11, 1, 1, 1, nil, true)
W.Skin.Accent(sub, "text")
sub:SetPoint("TOP", label, "BOTTOM", 0, -2)

-- text size: W.db.arrowTextScale (0.7 - 1.6), separate from the arrow's own size
local textScale = 1
local function sizePill()
    local s = math.max(1, textScale)
    local minW, maxW = 196 * s, 276 * s
    local wantW = math.max(dist:GetStringWidth() or 0, label:GetStringWidth() or 0, sub:GetStringWidth() or 0) + 18
    local pw = math.max(minW, math.min(maxW, wantW))
    pill:SetWidth(pw)
    for _, t in ipairs(texts) do t:SetWidth(pw - 12) end
    local h = 10 + math.max(14 * textScale, dist:GetStringHeight() or 14) + 3 + math.max(12 * textScale, label:GetStringHeight() or 12)
    if sub:GetText() ~= "" then h = h + 2 + math.max(11 * textScale, sub:GetStringHeight() or 11) end
    pill:SetHeight(h + 4)
end
local function applyTextScale()
    textScale = (W.db and W.db.arrowTextScale) or 1
    for _, t in ipairs(texts) do
        W.Skin.Font(t, math.floor(t.baseSize * textScale + 0.5), t.kind)
    end
    sizePill()
end
A.ApplyTextScale = applyTextScale

A.frame, A.tex, A.dist, A.label, A.sub, A.fade, A.modeIcon, A.statusIcon, A.pill, A.hearthButton =
    f, arrow, dist, label, sub, fade, modeIcon, statusIcon, pill, hearthBtn

---------------------------------------------------------------------------
local function lerp(a, b, t) return a + (b - a) * t end
-- 0 = facing (green) .. 0.5 = side (amber) .. 1 = behind (red)
local function colorFor(off)
    if off < 0.5 then
        local t = off / 0.5
        return lerp(0.40, 1.00, t), lerp(0.88, 0.78, t), lerp(0.45, 0.25, t)
    end
    local t = (off - 0.5) / 0.5
    return 1.00, lerp(0.78, 0.35, t), lerp(0.25, 0.30, t)
end

local function fmtTime(sec)
    if sec >= 3600 then return ("%dh %dm"):format(sec / 3600, (sec % 3600) / 60) end
    if sec >= 60 then return ("%dm %02ds"):format(sec / 60, sec % 60) end
    return ("%ds"):format(sec)
end

local elapsed, lastTextSig = 0, ""
local function update(_, dt)
    elapsed = elapsed + dt
    if elapsed < 0.03 then return end
    elapsed = 0

    local tgt = WP:ArrowTarget()
    if not tgt then
        f:SetAlpha(0)
        if hearthActive or hearthBtn:IsShown() then
            hearthActive = false
            syncHearth()
        end
        return
    end
    f:SetAlpha(1)
    local lbl, sb = tgt.label or "", tgt.sub or ""
    label:SetText(lbl)
    sub:SetText(sb)

    -- Hearthstone advice: no direction to walk, show a prominent clickable hearth medallion
    if tgt.hearth then
        local acc = W.Skin.ACCENT
        showStatus("hearth", acc[1], acc[2], acc[3], hearthHovered and 1 or 0.65)
        dist:SetText("use hearthstone")
        hearthActive = true
        syncHearth()
        if lastTextSig ~= lbl .. "|" .. sb .. "|hearth" then
            lastTextSig = lbl .. "|" .. sb .. "|hearth"
            sizePill()
        end
        return
    end
    if hearthActive or hearthBtn:IsShown() then
        hearthActive = false
        syncHearth()
    end

    local pc, px, py = T.PlayerWorld()
    if not pc or pc ~= tgt.cont then
        if tgt.crossing then
            showStatus("boat", 0.75, 0.60, 1.00)
        else
            showStatus("continent", 0.55, 0.78, 1.00)
        end
        dist:SetText("other continent")
        if lastTextSig ~= lbl .. "|" .. sb .. "|other" then
            lastTextSig = lbl .. "|" .. sb .. "|other"
            sizePill()
        end
        return
    end
    hideStatus()
    updateModeBadge(tgt)
    -- world coords: x grows north, y grows west
    local north, west = tgt.wx - px, tgt.wy - py
    local yards = math.sqrt(north * north + west * west)

    -- the same target as last time, and you just reached it: the pulse
    local key = (tgt.label or "") .. ":" .. math.floor(tgt.wx or 0) .. ":" .. math.floor(tgt.wy or 0)
    local here = yards <= (tgt.radius or 10)
    if here and key == arrivedKey and wasArrived == false then A.PlayArrive() end
    arrivedKey, wasArrived = key, here
    if here then
        arrow:Hide()
        hideModeBadge()
        ring:Show()
        dist:SetText("arrived")
        if lastTextSig ~= lbl .. "|" .. sb .. "|arrived" then
            lastTextSig = lbl .. "|" .. sb .. "|arrived"
            sizePill()
        end
        return
    end
    ring:Hide()
    arrow:Show()

    -- following the trail: the distance shown is the whole way back, not to the next bend
    local total = tgt.yards or yards
    local speed = GetUnitSpeed and W.Safe(GetUnitSpeed("player")) or 0
    local eta = speed and speed > 0 and ("  ·  " .. fmtTime(total / speed)) or ""
    dist:SetText(("%d yd%s"):format(total, eta))
    if lastTextSig ~= lbl .. "|" .. sb then
        lastTextSig = lbl .. "|" .. sb
        sizePill()
    end

    local facing = W.Safe(GetPlayerFacing and GetPlayerFacing())
    if not facing then
        -- the game isn't giving your facing right now (it can hide it): keep the last direction,
        -- greyed, rather than snapping the arrow to "straight ahead"
        arrow:SetVertexColor(0.55, 0.55, 0.55)
        A.lastFacingMissing = true
        return
    end
    A.lastFacingMissing = nil
    local bearing = math.atan2(west, north)          -- counter-clockwise from north, like facing
    local rot = (bearing - facing) % TAU
    arrow:SetRotation(rot)
    local off = (rot > math.pi and (TAU - rot) or rot) / math.pi
    arrow:SetVertexColor(colorFor(off))
    A.last = { yards = yards, bearing = bearing, facing = facing, rot = rot }
end

-- /ow arrow debug: everything the arrow is working from, to tell a data problem from a math one
function A:Debug()
    local map = C_Map.GetBestMapForUnit("player")
    local pc, px, py = T.PlayerWorld()
    W.Print(("player: map %s  world %s %.0f, %.0f"):format(tostring(map), tostring(pc), px or 0, py or 0))
    W.Print("facing:", tostring(W.Safe(GetPlayerFacing and GetPlayerFacing())))
    local c = WP:Current()
    if c then
        W.Print(("step target: %s  map %d  %.1f, %.1f  (%s)"):format(c.step.verb, c.map, c.x, c.y, c.name or "?"))
    else
        W.Print("no step target (this step has no location)")
    end
    local tgt = WP:ArrowTarget()
    if tgt then
        W.Print(("arrow points at: %s%s  world %s %.0f, %.0f"):format(tgt.label or "?", tgt.flight and " (flight advice)" or tgt.hearth and " (hearthstone advice)" or tgt.spot and " (nearest objective spot)" or tgt.trail and " (the way you came)" or "",
            tostring(tgt.cont), tgt.wx or 0, tgt.wy or 0))
    end
    if W.Trail then
        local pts = W.Trail:Points()
        W.Print(("trail: %d points (%s)"):format(#pts, W.db.trailBack == false and "path back off" or "path back on"))
    end
    if W.Hearth then
        local home = W.Hearth:Home()
        W.Print(("hearthstone: bound to %s, %s, %s"):format(tostring(W.Hearth:BindName()),
            home and "spot known" or "spot not learned yet (set it again, or walk into that town)",
            W.Hearth:Ready() and "ready" or "not ready"))
    end
    if A.last then
        W.Print(("distance %.0f yd, bearing %.0f deg, facing %.0f deg, arrow turned %.0f deg"):format(A.last.yards,
            math.deg(A.last.bearing) % 360, math.deg(A.last.facing) % 360, math.deg(A.last.rot)))
    end
end

---------------------------------------------------------------------------
-- placement, visibility, quick menu
---------------------------------------------------------------------------
local function place()
    f:ClearAllPoints()
    local p = W.db.arrowPoint
    if p then f:SetPoint(p[1], UIParent, p[2], p[3], p[4]) else f:SetPoint("TOP", UIParent, "TOP", 0, -140) end
    f:SetScale(W.db.arrowScale or 1)
    applyTextScale()
    syncHearth(true)
end

function A:Sync()
    local yielded = W.API and W.API.IsYielded("arrow")
    local want = W.db.arrow and not yielded and (WP:Current() ~= nil or WP:CorpseTarget() ~= nil)
    if want and not f:IsShown() then
        f:Show()
        f:SetScript("OnUpdate", update)
        syncHearth(true)
    elseif not want and f:IsShown() then
        f:SetScript("OnUpdate", nil)
        f:Hide()
        hearthActive = false
        syncHearth()
    end
    f:EnableMouse(not W.db.arrowLocked)
end

function A:Toggle()
    W.db.arrow = not W.db.arrow
    A:Sync()
    W:Fire("WF_SETTINGS_CHANGED")
end

f:SetScript("OnDragStart", function(self)
    if not W.db.arrowLocked then
        hearthDragging = true
        syncHearth()
        self:StartMoving()
    end
end)
f:SetScript("OnDragStop", function(self)
    self:StopMovingOrSizing()
    local p, _, rp, x, y = self:GetPoint()
    W.db.arrowPoint = { p, rp, x, y }
    hearthDragging = false
    syncHearth(true)
end)
function A:ShowMenu()
    if not W.Popups then W:Fire("WF_SHOW_OPTIONS") return end
    local areas = WP:Areas()
    local items = {
        { label = W.db.arrowLocked and "Unlock arrow" or "Lock arrow", checked = W.db.arrowLocked, onClick = function()
            W.db.arrowLocked = not W.db.arrowLocked
            W:Fire("WF_SETTINGS_CHANGED")
        end },
    }
    if areas and #areas > 1 then
        items[#items + 1] = { label = "Next mob area", onClick = function() WP:NextArea() end }
    end
    items[#items + 1] = { label = "Skip current step", onClick = function()
        local gid = W.Guide:Active() and W.Guide:Active().id
        local skipped = W.Guide:Skip(1)
        if skipped and W.UI and W.UI.ToastUndo then W.UI:ToastUndo(skipped, gid) end
    end }
    items[#items + 1] = { label = "Hide arrow", onClick = function() A:Toggle() end }
    items[#items + 1] = { sep = true }
    items[#items + 1] = { label = "Settings...", accent = true, onClick = function() W:Fire("WF_SHOW_OPTIONS") end }
    A.menu = W.Popups:ShowMenu(pill, items)
end

f:SetScript("OnMouseUp", function(_, button)
    if button == "RightButton" then A:ShowMenu() end
end)
f:SetScript("OnEnter", function(self)
    GameTooltip:SetOwner(self, "ANCHOR_BOTTOM")
    GameTooltip:AddLine("Onward arrow")
    GameTooltip:AddLine("Drag to move  ·  Right-click for quick menu", 0.7, 0.7, 0.7)
    GameTooltip:Show()
end)
f:SetScript("OnLeave", function() GameTooltip:Hide() end)

W:On("WF_INIT", function() registerHearthClicks() place() end)
W:On("WF_RESET_POSITION", place)
W:On("WF_TARGET_CHANGED", function() A:Sync() end)
W:On("WF_SETTINGS_CHANGED", function() place() A:Sync() end)
W:On("WF_HANDOFF_CHANGED", function() A:Sync() end)
W:On("CVAR_UPDATE", registerHearthClicks)
W:On("PLAYER_REGEN_ENABLED", function() registerHearthClicks() if hearthPending then syncHearth(true) end end)
W:On("BAG_UPDATE_DELAYED", function() if hearthActive or hearthBtn:IsShown() then syncHearth() end end)
W:On("BAG_UPDATE_COOLDOWN", function() if hearthActive or hearthBtn:IsShown() then syncHearth() end end)
W:On("HEARTHSTONE_BOUND", function() if hearthActive or hearthBtn:IsShown() then syncHearth() end end)
