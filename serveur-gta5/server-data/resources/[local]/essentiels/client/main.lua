-- =====================================================================
--  essentiels - côté client
-- =====================================================================

local function message(texte, couleur)
    TriggerEvent('chat:addMessage', {
        color = couleur or { 0, 200, 255 },
        args = { 'Serveur', texte },
    })
end

local function notification(texte)
    BeginTextCommandThefeedPost('STRING')
    AddTextComponentSubstringPlayerName(texte)
    EndTextCommandThefeedPostTicker(false, true)
end

-- Le serveur nous dit si on a le droit d'utiliser les commandes "fun"
local autorise = not Config.ReserveAuxAdmins
RegisterNetEvent('essentiels:autorisation', function(valeur)
    autorise = valeur or not Config.ReserveAuxAdmins
end)

local function verifierDroits()
    if not autorise then
        message("Tu n'as pas la permission d'utiliser cette commande.", { 255, 80, 80 })
        return false
    end
    return true
end

-- /voiture [modele] ----------------------------------------------------
RegisterCommand('voiture', function(_, args)
    if not verifierDroits() then return end

    local modele = args[1] or Config.VehiculeParDefaut
    local hash = GetHashKey(modele)

    if not IsModelInCdimage(hash) or not IsModelAVehicle(hash) then
        message(("Le véhicule '%s' n'existe pas."):format(modele), { 255, 80, 80 })
        return
    end

    RequestModel(hash)
    local limite = GetGameTimer() + 5000
    while not HasModelLoaded(hash) do
        if GetGameTimer() > limite then
            message("Impossible de charger le modèle.", { 255, 80, 80 })
            return
        end
        Wait(10)
    end

    local ped = PlayerPedId()

    -- Supprime l'ancien véhicule du joueur s'il est dedans
    local ancien = GetVehiclePedIsIn(ped, false)
    if ancien ~= 0 and GetPedInVehicleSeat(ancien, -1) == ped then
        SetEntityAsMissionEntity(ancien, true, true)
        DeleteVehicle(ancien)
    end

    local pos = GetEntityCoords(ped)
    local cap = GetEntityHeading(ped)
    local vehicule = CreateVehicle(hash, pos.x, pos.y, pos.z, cap, true, false)

    SetPedIntoVehicle(ped, vehicule, -1)
    SetVehicleOnGroundProperly(vehicule)
    SetVehicleNumberPlateText(vehicule, 'FIVEM')
    SetEntityAsNoLongerNeeded(vehicule)
    SetModelAsNoLongerNeeded(hash)

    notification(("~g~%s~s~ livré !"):format(modele))
end, false)

-- /dv : supprimer le véhicule ------------------------------------------
RegisterCommand('dv', function()
    local ped = PlayerPedId()
    local vehicule = GetVehiclePedIsIn(ped, false)
    if vehicule == 0 then
        message("Tu n'es pas dans un véhicule.")
        return
    end
    SetEntityAsMissionEntity(vehicule, true, true)
    DeleteVehicle(vehicule)
    notification("Véhicule supprimé.")
end, false)

-- /reparer --------------------------------------------------------------
RegisterCommand('reparer', function()
    local vehicule = GetVehiclePedIsIn(PlayerPedId(), false)
    if vehicule == 0 then
        message("Tu n'es pas dans un véhicule.")
        return
    end
    SetVehicleFixed(vehicule)
    SetVehicleDeformationFixed(vehicule)
    SetVehicleEngineHealth(vehicule, 1000.0)
    SetVehicleDirtLevel(vehicule, 0.0)
    notification("~g~Véhicule réparé.")
end, false)

-- /soigner --------------------------------------------------------------
RegisterCommand('soigner', function()
    local ped = PlayerPedId()
    SetEntityHealth(ped, GetEntityMaxHealth(ped))
    SetPedArmour(ped, 100)
    ClearPedBloodDamage(ped)
    notification("~g~Santé et armure au max.")
end, false)

-- /armes ----------------------------------------------------------------
RegisterCommand('armes', function()
    if not verifierDroits() then return end
    local ped = PlayerPedId()
    for _, arme in ipairs(Config.Armes) do
        GiveWeaponToPed(ped, GetHashKey(arme), Config.Munitions, false, false)
    end
    notification("~r~Armes données.")
end, false)

-- /tp : téléportation au point GPS --------------------------------------
RegisterCommand('tp', function()
    local blip = GetFirstBlipInfoId(8) -- 8 = marqueur placé sur la carte
    if not DoesBlipExist(blip) then
        message("Place d'abord un point sur la carte (menu Échap > Carte).")
        return
    end

    local cible = GetBlipInfoIdCoord(blip)
    local ped = PlayerPedId()
    local entite = ped
    local vehicule = GetVehiclePedIsIn(ped, false)
    if vehicule ~= 0 and GetPedInVehicleSeat(vehicule, -1) == ped then
        entite = vehicule
    end

    -- On cherche la hauteur du sol en descendant depuis le ciel
    FreezeEntityPosition(entite, true)
    local trouve, z = false, 0.0
    for hauteur = 1000.0, 0.0, -25.0 do
        SetEntityCoordsNoOffset(entite, cible.x, cible.y, hauteur, false, false, false)
        RequestCollisionAtCoord(cible.x, cible.y, hauteur)
        Wait(20)
        trouve, z = GetGroundZFor_3dCoord(cible.x, cible.y, hauteur, false)
        if trouve then break end
    end
    FreezeEntityPosition(entite, false)

    SetEntityCoordsNoOffset(entite, cible.x, cible.y, (trouve and z or 200.0) + 1.0, false, false, false)
    notification("Téléporté !")
end, false)

-- /meteo [type] et /heure [h] (locales au joueur) -----------------------
RegisterCommand('meteo', function(_, args)
    local type = string.upper(args[1] or 'EXTRASUNNY')
    SetWeatherTypeNowPersist(type)
    SetOverrideWeather(type)
    notification(("Météo : %s"):format(type))
end, false)

RegisterCommand('heure', function(_, args)
    local h = tonumber(args[1]) or 12
    NetworkOverrideClockTime(math.floor(h) % 24, 0, 0)
    notification(("Il est maintenant %dh"):format(math.floor(h) % 24))
end, false)

-- /aide -----------------------------------------------------------------
RegisterCommand('aide', function()
    message("/voiture [modèle]  /dv  /reparer  /soigner  /armes  /tp  /meteo [type]  /heure [h]  /monid")
    message("Admins : /annonce [texte]  /kick [id] [raison]  /bring [id]  /goto [id]")
end, false)

-- Suggestions dans le chat (auto-complétion)
CreateThread(function()
    TriggerEvent('chat:addSuggestion', '/voiture', 'Faire apparaître un véhicule', {
        { name = 'modèle', help = 'ex : adder, zentorno, t20, buzzard, police' },
    })
    TriggerEvent('chat:addSuggestion', '/dv', 'Supprimer ton véhicule')
    TriggerEvent('chat:addSuggestion', '/reparer', 'Réparer ton véhicule')
    TriggerEvent('chat:addSuggestion', '/soigner', 'Santé et armure au maximum')
    TriggerEvent('chat:addSuggestion', '/armes', 'Recevoir un lot d\'armes')
    TriggerEvent('chat:addSuggestion', '/tp', 'Se téléporter au point placé sur la carte')
    TriggerEvent('chat:addSuggestion', '/meteo', 'Changer la météo', {
        { name = 'type', help = 'EXTRASUNNY, CLEAR, RAIN, THUNDER, FOGGY, SNOW, XMAS' },
    })
    TriggerEvent('chat:addSuggestion', '/heure', 'Changer l\'heure', { { name = 'h', help = '0 à 23' } })
    TriggerEvent('chat:addSuggestion', '/aide', 'Liste des commandes')
    TriggerEvent('chat:addSuggestion', '/monid', 'Afficher tes identifiants (pour devenir admin)')

    TriggerServerEvent('essentiels:demanderAutorisation')
end)
