-- Places a rigged pet that plays its "living" idle in a loop.
-- Prerequisites: import_pet.luau (mode "mesh") and import_anim.luau (mode "anim") run with _G.PET_ID = "<ID>_RIG"
-- (attributes <ID>_RIG_Body / _Eyes / _Eyes_Tex / _Anim_Idle of ServerStorage.PetAssets).
--   _G.PET_ID = "SMILODON"                    -- without the _RIG suffix
--   _G.PET_REPLACE = workspace.MyOldPet       -- optional: model replaced, its scale and pivot are kept
--                                             --  (the old one is moved to ServerStorage.PetBackups)
--   _G.PET_CFRAME = CFrame.new(0, 50, 0)      -- otherwise: placement (pivot = centre on the ground)
--   _G.PET_SCALE = 3                          -- otherwise: scale (the animation's translations follow ScaleTo)
--   _G.PET_PARENT = workspace                 -- optional
--   loadstring(game:GetService("HttpService"):GetAsync("http://127.0.0.1:34891/place_idle_pet.luau", true))()
-- The model carries its own server Script (visible in Run mode, replicated to clients) that plays the idle.
local HS = game:GetService("HttpService")
local AS = game:GetService("AssetService")
local SS = game:GetService("ServerStorage")
local BASE = _G.PET_BASE or "http://127.0.0.1:34891/"
local store = SS:WaitForChild("PetAssets")
local id = _G.PET_ID
local rid = id .. "_RIG"

local function centerOf(verts)
	local mn, mx = Vector3.new(1e9, 1e9, 1e9), Vector3.new(-1e9, -1e9, -1e9)
	for _, v in ipairs(verts) do
		local p = Vector3.new(v[1], v[2], v[3])
		mn, mx = mn:Min(p), mx:Max(p)
	end
	return (mn + mx) / 2
end

local data = HS:JSONDecode(HS:GetAsync(BASE .. "pets/" .. rid .. ".json", true))
local m = Instance.new("Model")
m.Name = id
local body
for meshName, md in pairs(data.meshes) do
	local meshId = store:GetAttribute(rid .. "_" .. meshName)
	assert(meshId, "missing mesh: " .. rid .. "_" .. meshName)
	local mp = AS:CreateMeshPartAsync(Content.fromAssetId(meshId))
	mp.Name = meshName
	mp.Anchored = meshName == "Body"
	mp.CanCollide = false
	mp.Color = Color3.new(1, 1, 1)
	if md.smooth then
		mp.Material = Enum.Material.SmoothPlastic
		local tex = store:GetAttribute(rid .. "_" .. meshName .. "_Tex")
		if md.texture and tex then mp.TextureID = "rbxassetid://" .. tex end
	else
		mp.Material = Enum.Material.Plastic
		if _G.PET_MATERIAL_VARIANT then mp.MaterialVariant = _G.PET_MATERIAL_VARIANT end
	end
	mp.CFrame = CFrame.new(centerOf(md.verts))
	mp.Parent = m
	if meshName == "Body" then body = mp end
end
-- bones under Body, positions relative to the parent (rest pose = no rotation)
local posOf, inst = {}, {}
for _, b in ipairs(data.bones) do posOf[b.name] = Vector3.new(b.pos[1], b.pos[2], b.pos[3]) end
for _, b in ipairs(data.bones) do
	local bone = Instance.new("Bone")
	bone.Name = b.name
	if b.parent then
		bone.CFrame = CFrame.new(posOf[b.name] - posOf[b.parent])
		bone.Parent = inst[b.parent]
	else
		bone.CFrame = CFrame.new(posOf[b.name] - body.Position)
		bone.Parent = body
	end
	inst[b.name] = bone
end
for _, p in ipairs(m:GetChildren()) do
	if p:IsA("MeshPart") and p ~= body then
		local w = Instance.new("WeldConstraint")
		w.Part0, w.Part1 = body, p
		w.Parent = p
	end
end
m.PrimaryPart = body
local ctrl = Instance.new("AnimationController")
ctrl.Parent = m
Instance.new("Animator").Parent = ctrl
local old = _G.PET_REPLACE
local oldHl = old and old:FindFirstChildOfClass("Highlight")
local hl = oldHl and oldHl:Clone() or Instance.new("Highlight")
if not oldHl then
	hl.FillTransparency = 1
	hl.OutlineColor = Color3.new(0, 0, 0)
	hl.OutlineTransparency = 0
	hl.DepthMode = Enum.HighlightDepthMode.Occluded
end
hl.Parent = m
local lo = math.huge
for _, md in pairs(data.meshes) do
	for _, v in ipairs(md.verts) do lo = math.min(lo, v[2]) end
end
m.WorldPivot = CFrame.new(body.Position.X, lo, body.Position.Z)
if old then
	m:ScaleTo(old:GetScale())
	m:PivotTo(old:GetPivot())
else
	if _G.PET_SCALE then m:ScaleTo(_G.PET_SCALE) end
	m:PivotTo(_G.PET_CFRAME or CFrame.new(0, 50, 0))
end
local animId = store:GetAttribute(rid .. "_Anim_Idle")
assert(animId, "missing animation: " .. rid .. "_Anim_Idle")
m:SetAttribute("IdleAnim", "rbxassetid://" .. animId)

local s = Instance.new("Script")
s.Name = "PlayIdle"
s.RunContext = Enum.RunContext.Server
s.Source = [[
-- Plays the "living" idle of this pet in a loop.
local m = script.Parent
local animator = m:WaitForChild("AnimationController"):WaitForChild("Animator")
local a = Instance.new("Animation")
a.AnimationId = m:GetAttribute("IdleAnim")
local tr = animator:LoadAnimation(a)
tr.Looped = true
tr:Play(0)
-- start offset so that several pets don't breathe in sync
task.defer(function()
	if tr.Length > 0 then tr.TimePosition = (#m.Name * 1.37) % tr.Length end
end)
]]
s.Parent = m

if old then
	local bk = SS:FindFirstChild("PetBackups") or Instance.new("Folder")
	bk.Name = "PetBackups"
	bk.Parent = SS
	m.Parent = _G.PET_PARENT or old.Parent
	old.Parent = bk
else
	m.Parent = _G.PET_PARENT or workspace
end
local _, size = m:GetBoundingBox()
print(id, "placed, scale", string.format("%.3f", m:GetScale()), "size", tostring(size))
