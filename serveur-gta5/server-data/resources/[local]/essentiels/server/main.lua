-- =====================================================================
--  essentiels - côté serveur
-- =====================================================================

local function estAdmin(source)
    return source == 0 or IsPlayerAceAllowed(source, 'essentiels.admin')
end

local function message(cible, texte, couleur)
    TriggerClientEvent('chat:addMessage', cible, {
        color = couleur or { 0, 200, 255 },
        args = { 'Serveur', texte },
    })
end

local function refuser(source)
    if source == 0 then return end
    message(source, "Commande réservée aux admins.", { 255, 80, 80 })
end

local function joueurValide(id)
    id = tonumber(id)
    return id and GetPlayerName(id) ~= nil and id or nil
end

-- Bienvenue + annonce de connexion -------------------------------------
AddEventHandler('playerJoining', function()
    local source = source
    local nom = GetPlayerName(source)
    print(('[essentiels] %s (id %d) a rejoint. Identifiants : %s'):format(
        nom, source, table.concat(GetPlayerIdentifiers(source), ', ')))

    message(-1, ('%s a rejoint le serveur.'):format(nom), { 120, 255, 120 })
    SetTimeout(5000, function()
        if GetPlayerName(source) then
            message(source, Config.MessageBienvenue)
        end
    end)
end)

AddEventHandler('playerDropped', function(raison)
    message(-1, ('%s a quitté le serveur (%s).'):format(GetPlayerName(source) or '?', raison), { 200, 200, 200 })
end)

RegisterNetEvent('essentiels:demanderAutorisation', function()
    local source = source
    TriggerClientEvent('essentiels:autorisation', source, estAdmin(source))
end)

-- /monid ----------------------------------------------------------------
RegisterCommand('monid', function(source)
    if source == 0 then return end
    message(source, ('Ton ID en jeu : %d'):format(source))
    for _, identifiant in ipairs(GetPlayerIdentifiers(source)) do
        if identifiant:find('^license:') or identifiant:find('^fivem:') then
            message(source, identifiant)
        end
    end
end, false)

-- Commandes admin --------------------------------------------------------
RegisterCommand('annonce', function(source, args)
    if not estAdmin(source) then return refuser(source) end
    local texte = table.concat(args, ' ')
    if texte == '' then return end
    TriggerClientEvent('chat:addMessage', -1, {
        color = { 255, 200, 0 },
        args = { 'ANNONCE', texte },
    })
end, false)

RegisterCommand('kick', function(source, args)
    if not estAdmin(source) then return refuser(source) end
    local cible = joueurValide(args[1])
    if not cible then
        if source ~= 0 then message(source, 'ID de joueur invalide.') end
        return
    end
    table.remove(args, 1)
    local raison = #args > 0 and table.concat(args, ' ') or 'Expulsé par un admin'
    DropPlayer(cible, raison)
end, false)

RegisterCommand('bring', function(source, args)
    if source == 0 or not estAdmin(source) then return refuser(source) end
    local cible = joueurValide(args[1])
    if not cible then return message(source, 'ID de joueur invalide.') end
    local pos = GetEntityCoords(GetPlayerPed(source))
    SetEntityCoords(GetPlayerPed(cible), pos.x + 1.0, pos.y, pos.z, false, false, false, false)
end, false)

RegisterCommand('goto', function(source, args)
    if source == 0 or not estAdmin(source) then return refuser(source) end
    local cible = joueurValide(args[1])
    if not cible then return message(source, 'ID de joueur invalide.') end
    local pos = GetEntityCoords(GetPlayerPed(cible))
    SetEntityCoords(GetPlayerPed(source), pos.x + 1.0, pos.y, pos.z, false, false, false, false)
end, false)
