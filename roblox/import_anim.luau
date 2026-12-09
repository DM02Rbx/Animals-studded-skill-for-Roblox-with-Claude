-- Uploads the animations of a pet (pets/<ID>_clips.json from animation/rig_idle.py) to Roblox.
--   _G.PET_ID = "SMILODON_RIG" ; _G.PET_MODE = "anim"   -- or "bench"
--   loadstring(game:GetService("HttpService"):GetAsync("http://127.0.0.1:34891/import_anim.luau", true))()
-- anim : builds one KeyframeSequence per clip (root Pose "Body" with weight 0, then the nested bones) and uploads it
--        with CreateAssetAsync; ids = attributes <ID>_Anim_<Clip> of ServerStorage.PetAssets.
--        IMPORTANT: an animation only plays in places owned by the same creator (user or group). Set
--        _G.ANIM_CREATOR = { CreatorId = <id>, CreatorType = Enum.AssetCreatorType.Group } to upload under a group.
-- bench: on workspace.PetBench.<ID> (built by import_pet.luau in "bench" mode at scale 1): plays the clips of
--        _G.PET_LAYOUT (default: Idle), moving ones walk in a circle. Client-side Script (RunContext = Client).
local HS = game:GetService("HttpService")
local AS = game:GetService("AssetService")
local SS = game:GetService("ServerStorage")
local BASE = _G.PET_BASE or "http://127.0.0.1:34891/"
local ID = _G.PET_ID
local MODE = _G.PET_MODE
local store = SS:WaitForChild("PetAssets")
local pet = HS:JSONDecode(HS:GetAsync(BASE .. "pets/" .. ID .. ".json", true))
local clips = HS:JSONDecode(HS:GetAsync(BASE .. "pets/" .. ID .. "_clips.json", true)).clips
local parentOf = {}
for _, b in ipairs(pet.bones) do parentOf[b.name] = b.parent end

local function kfsOf(c)
	local kfs = Instance.new("KeyframeSequence")
	kfs.Name = ID .. "_" .. c.name
	kfs.Loop = c.loop
	kfs.Priority = Enum.AnimationPriority[c.priority]
	local w0 = {}
	for _, b in ipairs(c.weight0) do w0[b] = true end
	for _, fr in ipairs(c.frames) do
		local kf = Instance.new("Keyframe")
		kf.Time = fr.t
		local root = Instance.new("Pose")
		root.Name = "Body" -- must match the MeshPart that holds the bones
		root.Weight = 0
		root.Parent = kf
		local poses = {}
		for _, b in ipairs(c.bones) do
			local v = fr.poses[b]
			local p = Instance.new("Pose")
			p.Name = b
			p.CFrame = CFrame.new(table.unpack(v))
			p.Weight = w0[b] and 0 or 1
			p.EasingStyle = Enum.PoseEasingStyle.Linear
			p.Parent = poses[parentOf[b]] or root
			poses[b] = p
		end
		kf.Parent = kfs
	end
	return kfs
end

if MODE == "anim" then
	for name, c in pairs(clips) do
		local kfs = kfsOf(c)
		kfs.Parent = store
		local params = { Name = "Pet " .. ID .. " " .. name, Description = "Pet " .. ID }
		if _G.ANIM_CREATOR then
			params.CreatorId = _G.ANIM_CREATOR.CreatorId
			params.CreatorType = _G.ANIM_CREATOR.CreatorType
		end
		local id, last
		for _ = 1, 3 do
			local ok, result, aid = pcall(AS.CreateAssetAsync, AS, kfs, Enum.AssetType.Animation, params)
			if ok and result == Enum.CreateAssetResult.Success then id = aid break end
			last = tostring(ok) .. " " .. tostring(result) .. " " .. tostring(aid)
			task.wait(2)
		end
		print(name, tostring(id), tostring(last), "frames", #c.frames, "speed", tostring(c.speed))
		if id then
			store:SetAttribute(ID .. "_Anim_" .. name, id)
			store:SetAttribute(ID .. "_Speed_" .. name, c.speed)
		end
		kfs:Destroy()
	end
	return
end

if MODE == "bench" then
	-- _G.PET_LAYOUT = { { clip = "Idle", x = -30 }, { clip = "Walk", x = -12, radius = 6 }, ... } (x relative to the plate)
	-- _G.PET_HOVER = flying height (flying pets); the row (Z) is the one of the pet placed by import_pet.luau.
	local bench = workspace:WaitForChild("PetBench")
	local folder = bench:FindFirstChild(ID)
	local src = folder and folder:FindFirstChild(ID .. "_x1")
	assert(src, "run import_pet.luau in \"bench\" mode at scale 1 first")
	local O = bench.Plate.Position + Vector3.new(0, 1, 0)
	for _, ch in ipairs(folder:GetChildren()) do
		if ch:IsA("Model") and ch ~= src then ch:Destroy() end
		if ch:IsA("Script") then ch:Destroy() end
	end
	local layout = _G.PET_LAYOUT or { { clip = "Idle", x = -30 } }
	local z, y = src:GetPivot().Z, src:GetPivot().Y
	for i, e in ipairs(layout) do
		local m = i == 1 and src or src:Clone()
		m.Name = ID .. "_" .. e.clip
		m.Parent = folder
		local speed = e.speed or store:GetAttribute(ID .. "_Speed_" .. e.clip)
		m:SetAttribute("Clip", e.clip)
		m:SetAttribute("ClipId", store:GetAttribute(ID .. "_Anim_" .. e.clip))
		m:SetAttribute("BlinkId", store:GetAttribute(ID .. "_Anim_Blink"))
		m:SetAttribute("Hover", _G.PET_HOVER)
		if e.radius then
			m:SetAttribute("Speed", speed)
			m:SetAttribute("Radius", e.radius)
			m:PivotTo(CFrame.new(O.X + e.x + e.radius, y, z))
		else
			m:PivotTo(CFrame.new(O.X + e.x, y, z) * CFrame.Angles(0, math.rad(-120), 0))
		end
		local bb = m.PrimaryPart:FindFirstChildOfClass("BillboardGui")
		if bb then
			bb.TextLabel.Text = speed and speed > 0 and string.format("%s (%.1f studs/s)", e.clip, speed) or e.clip
			if _G.PET_HOVER then bb.StudsOffsetWorldSpace += Vector3.new(0, _G.PET_HOVER, 0) end
		end
	end
	local sc = Instance.new("Script")
	sc.Name = "AnimateBench"
	sc.RunContext = Enum.RunContext.Client
	sc.Source = [[
local RS = game:GetService("RunService")
local folder = script.Parent
for _, m in ipairs(folder:GetChildren()) do
	if m:IsA("Model") and m:GetAttribute("ClipId") then
		local animator = m:FindFirstChildWhichIsA("AnimationController"):FindFirstChildOfClass("Animator")
		local function load(id)
			local a = Instance.new("Animation")
			a.AnimationId = "rbxassetid://" .. id
			return animator:LoadAnimation(a)
		end
		local track = load(m:GetAttribute("ClipId"))
		track.Looped = true
		track:Play(0)
		if m:GetAttribute("BlinkId") then
			local blink = load(m:GetAttribute("BlinkId"))
			blink.Looped = false
			task.spawn(function()
				while m.Parent do
					task.wait(2 + math.random() * 3)
					blink:Play(0)
				end
			end)
		end
		local hover = m:GetAttribute("Hover") or 0
		local speed, r = m:GetAttribute("Speed"), m:GetAttribute("Radius")
		if hover ~= 0 and not (speed and r) then m:PivotTo(m:GetPivot() + Vector3.new(0, hover, 0)) end
		if speed and r then
			-- circle going through the pet's position at start (the bench can be moved)
			local c = m:GetPivot().Position - Vector3.new(r, -hover, 0)
			local a = 0
			RS.RenderStepped:Connect(function(dt)
				a += speed * dt / r
				local pos = c + Vector3.new(math.cos(a) * r, 0, math.sin(a) * r)
				local dir = Vector3.new(-math.sin(a), 0, math.cos(a))
				m:PivotTo(CFrame.lookAt(pos, pos + dir))
			end)
		end
	end
end
]]
	sc.Parent = folder
	print("bench ready:", #layout, "pets")
end
