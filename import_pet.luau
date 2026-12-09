-- Imports a pet (JSON of tools/blend_to_pet_json.py or animation/rig_idle.py) into Roblox Studio.
-- Run from the Studio command bar or a plugin (HttpService:GetAsync needs "Allow HTTP Requests" ON in Game Settings):
--   _G.PET_ID = "SMILODON" ; _G.PET_MODE = "mesh"   -- or "bench"
--   loadstring(game:GetService("HttpService"):GetAsync("http://127.0.0.1:34891/import_pet.luau", true))()
-- The folder served by `python -m http.server 34891 --bind 127.0.0.1` must contain this file and a pets/ folder
-- with <ID>.json (+ the .rgba textures next to it).
-- mesh : uploads Body (+ Eyes / Mouth) with per-face colours and bones (CreateAssetAsync, under your account);
--        asset ids are stored as attributes <ID>_<Mesh> (and <ID>_<Mesh>_Tex) of ServerStorage.PetAssets.
-- bench: builds the pet from those ids on workspace.PetBench (a simple plate), at the scales of _G.PET_SCALES.
-- Options: _G.PET_BASE (server URL), _G.PET_MATERIAL_VARIANT (MaterialVariant name for the body, e.g. a studs
--          variant; nil = plain Plastic), _G.PET_ROW (bench row), _G.PET_SCALES (default { 1 }).
local HS = game:GetService("HttpService")
local AS = game:GetService("AssetService")
local SS = game:GetService("ServerStorage")
local BASE = _G.PET_BASE or "http://127.0.0.1:34891/"
local ID = _G.PET_ID
local MODE = _G.PET_MODE
local store = SS:FindFirstChild("PetAssets")
if not store then
	store = Instance.new("Folder")
	store.Name = "PetAssets"
	store.Parent = SS
end
local data = HS:JSONDecode(HS:GetAsync(BASE .. "pets/" .. ID .. ".json", true))

local function upload(obj, kind, name)
	local params = { Name = name, Description = "Pet " .. ID }
	local last
	for _ = 1, 3 do
		local ok, result, id = pcall(AS.CreateAssetAsync, AS, obj, kind, params)
		if ok and result == Enum.CreateAssetResult.Success then return id end
		last = tostring(ok) .. " " .. tostring(result) .. " " .. tostring(id)
		task.wait(2)
	end
	return nil, last
end

local function centerOf(verts)
	local mn, mx = Vector3.new(1e9, 1e9, 1e9), Vector3.new(-1e9, -1e9, -1e9)
	for _, v in ipairs(verts) do
		local p = Vector3.new(v[1], v[2], v[3])
		mn, mx = mn:Min(p), mx:Max(p)
	end
	return (mn + mx) / 2, mx - mn
end

local function planarUV(p, n)
	local ax, ay, az = math.abs(n.X), math.abs(n.Y), math.abs(n.Z)
	if ay >= ax and ay >= az then return Vector2.new(p.X / 2, p.Z / 2) end
	if ax >= az then return Vector2.new(p.Z / 2, p.Y / 2) end
	return Vector2.new(p.X / 2, p.Y / 2)
end

local function buildMesh(m, center)
	local em = AS:CreateEditableMesh()
	local index, boneIds = {}, {}
	for i, b in ipairs(data.bones) do index[b.name] = i end
	for i, b in ipairs(data.bones) do
		-- AddBone needs Virtual = false to keep the skinning in the uploaded asset
		local props = { Name = b.name, Virtual = false, CFrame = CFrame.new(Vector3.new(b.pos[1], b.pos[2], b.pos[3]) - center) }
		if b.parent then props.ParentId = boneIds[index[b.parent]] end
		boneIds[i] = em:AddBone(props)
	end
	local vids, pos = {}, {}
	for i, v in ipairs(m.verts) do
		local p = Vector3.new(v[1], v[2], v[3]) - center
		local id = em:AddVertex(p)
		vids[i], pos[i] = id, p
		local ids, ws = {}, {}
		for _, w in ipairs(m.weights[i]) do
			table.insert(ids, boneIds[w[1] + 1])
			table.insert(ws, w[2])
		end
		-- order matters: bones first, then weights
		em:SetVertexBones(id, ids)
		em:SetVertexBoneWeights(id, ws)
	end
	local colorIds = {}
	for f, face in ipairs(m.faces) do
		local a, b, c = face[1] + 1, face[2] + 1, face[3] + 1
		local fid = em:AddTriangle(vids[a], vids[b], vids[c])
		local n = Vector3.new(m.normals[f][1], m.normals[f][2], m.normals[f][3])
		local nid = em:AddNormal(n)
		em:SetFaceNormals(fid, { nid, nid, nid })
		if m.uvs then
			local t = m.uvs[f]
			em:SetFaceUVs(fid, { em:AddUV(Vector2.new(t[1][1], t[1][2])), em:AddUV(Vector2.new(t[2][1], t[2][2])), em:AddUV(Vector2.new(t[3][1], t[3][2])) })
		else
			em:SetFaceUVs(fid, { em:AddUV(planarUV(pos[a], n)), em:AddUV(planarUV(pos[b], n)), em:AddUV(planarUV(pos[c], n)) })
		end
		local col = m.colors[f]
		local key = col[1] .. "," .. col[2] .. "," .. col[3]
		local cid = colorIds[key]
		if not cid then
			cid = em:AddColor(Color3.fromRGB(col[1], col[2], col[3]), 1)
			colorIds[key] = cid
		end
		em:SetFaceColors(fid, { cid, cid, cid })
	end
	return em
end

if MODE == "mesh" then
	for name, m in pairs(data.meshes) do
		local attr = ID .. "_" .. name
		local c = centerOf(m.verts)
		local em = buildMesh(m, c)
		local id, err = upload(em, Enum.AssetType.Mesh, "Pet " .. ID .. " " .. name)
		print(attr, tostring(id), tostring(err), "triangles", #m.faces)
		if id then store:SetAttribute(attr, id) end
		em:Destroy()
		-- texture (raw RGBA, top row first) -> Roblox image; attribute <ID>_<mesh>_Tex
		if m.texture then
			local raw = HS:GetAsync(BASE .. "pets/" .. m.texture, true)
			local size = Vector2.new(m.texSize[1], m.texSize[2])
			local img = AS:CreateEditableImage({ Size = size })
			img:WritePixelsBuffer(Vector2.zero, size, buffer.fromstring(raw))
			local tid, terr = upload(img, Enum.AssetType.Image, "Pet " .. ID .. " " .. name .. " texture")
			print(attr .. "_Tex", tostring(tid), tostring(terr), "bytes", #raw)
			if tid then store:SetAttribute(attr .. "_Tex", tid) end
			img:Destroy()
		end
	end
	return
end

-- ------------------------------------------------------------------ building the pet model
local function buildPet(name)
	local m = Instance.new("Model")
	m.Name = name
	local posOf = {}
	for _, b in ipairs(data.bones) do posOf[b.name] = Vector3.new(b.pos[1], b.pos[2], b.pos[3]) end
	local body
	for meshName, md in pairs(data.meshes) do
		local c = centerOf(md.verts)
		local meshId = store:GetAttribute(ID .. "_" .. meshName)
		assert(meshId, "missing mesh id: run mode \"mesh\" first (" .. ID .. "_" .. meshName .. ")")
		local mp = AS:CreateMeshPartAsync(Content.fromAssetId(meshId))
		mp.Name = meshName
		mp.Anchored = meshName == "Body"
		mp.CanCollide = false
		mp.Color = Color3.new(1, 1, 1) -- white part colour: the face colours of the mesh show as they are
		if md.smooth then
			mp.Material = Enum.Material.SmoothPlastic
			local tex = store:GetAttribute(ID .. "_" .. meshName .. "_Tex")
			if md.texture and tex then mp.TextureID = "rbxassetid://" .. tex end
		else
			mp.Material = Enum.Material.Plastic
			-- never put a TextureID on the body: it would hide the MaterialVariant (studs)
			if _G.PET_MATERIAL_VARIANT then mp.MaterialVariant = _G.PET_MATERIAL_VARIANT end
		end
		mp.CFrame = CFrame.new(c)
		mp.Parent = m
		if meshName == "Body" then body = mp end
	end
	-- bones under Body, positions relative to the parent (rest pose = no rotation)
	local inst = {}
	local cBody = body.Position
	for _, b in ipairs(data.bones) do
		local bone = Instance.new("Bone")
		bone.Name = b.name
		if b.parent then
			bone.CFrame = CFrame.new(posOf[b.name] - posOf[b.parent])
			bone.Parent = inst[b.parent]
		else
			bone.CFrame = CFrame.new(posOf[b.name] - cBody)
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
	local hl = Instance.new("Highlight") -- black cartoon outline
	hl.FillTransparency = 1
	hl.OutlineColor = Color3.new(0, 0, 0)
	hl.OutlineTransparency = 0
	hl.DepthMode = Enum.HighlightDepthMode.Occluded
	hl.Parent = m
	-- pivot = centre, on the ground
	local lo = math.huge
	for _, md in pairs(data.meshes) do
		for _, v in ipairs(md.verts) do lo = math.min(lo, v[2]) end
	end
	m.WorldPivot = CFrame.new(cBody.X, lo, cBody.Z)
	return m
end

local function label(part, text, h)
	local bb = Instance.new("BillboardGui")
	bb.Size = UDim2.fromOffset(300, 60)
	bb.StudsOffsetWorldSpace = Vector3.new(0, h or 4, 0)
	bb.AlwaysOnTop = true
	bb.LightInfluence = 0
	local t = Instance.new("TextLabel")
	t.Size = UDim2.fromScale(1, 1)
	t.BackgroundTransparency = 1
	t.TextScaled = true
	t.Font = Enum.Font.FredokaOne
	t.TextColor3 = Color3.new(1, 1, 1)
	t.TextStrokeTransparency = 0
	t.Text = text
	t.Parent = bb
	bb.Parent = part
end

if MODE == "bench" then
	local root = workspace:FindFirstChild("PetBench")
	local O
	if not root then
		root = Instance.new("Model")
		root.Name = "PetBench"
		local plate = Instance.new("Part")
		plate.Name = "Plate"
		plate.Anchored = true
		plate.Size = Vector3.new(110, 2, 44)
		plate.CFrame = CFrame.new(0, 49, 0)
		plate.Color = Color3.fromRGB(110, 200, 80)
		plate.Material = Enum.Material.Plastic
		plate.Parent = root
		root.Parent = workspace
	end
	O = root.Plate.Position + Vector3.new(0, 1, 0)
	local old = root:FindFirstChild(ID)
	if old then old:Destroy() end
	local folder = Instance.new("Folder")
	folder.Name = ID
	folder.Parent = root
	local row = tonumber(_G.PET_ROW) or 0
	local z = O.Z - 12 + row * 14
	local scales = _G.PET_SCALES or { 1 }
	local x = O.X - 36
	for _, s in ipairs(scales) do
		local m = buildPet(ID .. "_x" .. s)
		m.Parent = folder
		m:PivotTo(CFrame.new(x, O.Y, z) * CFrame.Angles(0, math.rad(-120), 0))
		if s ~= 1 then m:ScaleTo(s) end
		local bcf, size = m:GetBoundingBox()
		m:PivotTo(m:GetPivot() + Vector3.new(0, O.Y - (bcf.Y - size.Y / 2), 0))
		label(m.PrimaryPart, string.format("%s  height %.1f studs", ID, size.Y), size.Y * 0.5 + 1.5)
		print(m.Name, "skinned", tostring(m.PrimaryPart.HasSkinnedMesh), "size", tostring(size))
		x += 12 + 6 * s
	end
end
