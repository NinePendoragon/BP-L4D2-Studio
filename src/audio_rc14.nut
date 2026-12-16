// Same entry point in every BP pack. Each role contributes only its own list.
if (!("BPStudioAudioRC14" in getroottable())) {
    ::BPStudioAudioRC14 <- {
        banks = {},
        last = {},
        logged = {},
        previous = {},
        pickupItems = {
            sniper_military = "bls", rifle_ak47 = "rbl",
            autoshotgun = "pfm", shotgun_spas = "lan"
        },
        pickupUntil = {},
        function once(key, message) {
            if (key in logged) return
            logged[key] <- true
            printl("[BPStudio] " + message)
        },
        function modelKey(actor) {
            local parts = split(actor.GetModelName().tolower(), "/\\")
            if (!parts.len()) return ""
            return "models/survivors/" + parts[parts.len()-1]
        },
        function listening() {
            if (!("GameEventCallbacks" in getroottable()) ||
                !("adrenaline_used" in ::GameEventCallbacks)) return false
            foreach (scope in ::GameEventCallbacks.adrenaline_used)
                if (scope == this) return true
            return false
        },
        // Local console probe: bypass event dispatch, keep the actual player and WAV.
        function test() {
            printl("[BPStudio] RC14 listening=" + listening() + " banks=" + banks.len())
            local actor = null
            while ((actor = Entities.FindByClassname(actor,"player")) != null) {
                if (!actor.IsSurvivor()) continue
                local model = modelKey(actor)
                if (!(model in banks) || !("adrenaline" in banks[model])) continue
                local sound = banks[model].adrenaline[0][0]
                printl("[BPStudio] test -> " + sound)
                EmitSoundOn(sound,actor)
                return
            }
            printl("[BPStudio] test: no matching survivor with adrenaline audio")
        },
        // Track the survivor handle, even when the bot and human swap control.
        pinProps = ["m_tongueOwner","m_pounceAttacker","m_jockeyAttacker",
                    "m_carryAttacker","m_pummelAttacker"],
        distress = {},
        pendingThanks = {},
        won = false,
        function controller(actor) {
            foreach (prop in pinProps) {
                local owner=NetProps.GetPropEntity(actor,prop)
                if (owner!=null) return owner
            }
            return null
        },
        function down(actor) {
            return actor.IsIncapacitated() || NetProps.GetPropInt(actor,"m_isHangingFromLedge")!=0
        },
        function feedback(actor,action,delay) {
            if (actor==null || !actor.IsSurvivor() || actor.IsDead() || actor.IsDying()) return
            local model=modelKey(actor)
            if (!(model in banks) || !(action in banks[model])) return
            if (action!="help" && (down(actor) || controller(actor)!=null)) return
            local key=model+":"+action
            local now=Time()
            if (key in last && now>=last[key] && now-last[key]<delay) return
            local clips=banks[model][action][0]
            local pick=RandomInt(0,clips.len()-1)
            if (clips.len()>1 && key in previous && previous[key]==pick)
                pick=(pick+RandomInt(1,clips.len()-1))%clips.len()
            EmitSoundOn(clips[pick],actor)
            last[key] <- now
            previous[key] <- pick
            once("emit:"+key,"emit="+action+" -> "+clips[pick])
        },
        function queueThanks(e,helper,target,wait=0.6) {
            if (!idleActive || !(helper in e) || !(target in e) ||
                !e[helper] || !e[target] || e[helper]==e[target]) return
            local who=GetPlayerFromUserID(e[helper])
            local saved=GetPlayerFromUserID(e[target])
            if (who==null || !who.IsSurvivor() || saved==null || !saved.IsSurvivor()) return
            local model=modelKey(saved)
            if (!(model in banks) || !("thanks" in banks[model])) return
            // Release can be reported a frame before the pin handle is cleared.
            pendingThanks[saved] <- {model=model,due=Time()+wait}
        },
        function OnGameEvent_revive_success(e) { queueThanks(e,"userid","subject") },
        function OnGameEvent_pounce_stopped(e) { queueThanks(e,"userid","victim") },
        function OnGameEvent_choke_stopped(e) { queueThanks(e,"userid","victim") },
        function OnGameEvent_tongue_pull_stopped(e) { queueThanks(e,"userid","victim") },
        function OnGameEvent_jockey_ride_end(e) { queueThanks(e,"rescuer","victim") },
        function OnGameEvent_charger_pummel_end(e) { queueThanks(e,"rescuer","victim") },
        function OnGameEvent_survivor_rescued(e) { queueThanks(e,"rescuer","victim") },
        function OnGameEvent_tank_killed(e) {
            if ("attacker" in e && e.attacker) feedback(GetPlayerFromUserID(e.attacker),"tank",1.0)
        },
        function OnGameEvent_witch_killed(e) {
            if ("userid" in e && e.userid) feedback(GetPlayerFromUserID(e.userid),"witch",1.0)
        },
        function OnGameEvent_player_death(e) {
            if (!("userid" in e) || !e.userid || !("attacker" in e) || !e.attacker) return
            local victim=GetPlayerFromUserID(e.userid)
            if (victim==null || victim.IsSurvivor()) return
            local kind=victim.GetZombieType()
            if (kind<1 || kind>6) return
            local killer=GetPlayerFromUserID(e.attacker)
            if (killer==null || !killer.IsSurvivor()) return
            feedback(killer,"special",2.5)
            // A carry can end on the attacker's death before a pummel starts.
            foreach (saved,state in distress)
                if (state.owner==victim && saved!=killer && !(saved in pendingThanks))
                    pendingThanks[saved] <- {model=state.model,due=Time()+1.8}
        },
        function victory() {
            if (won) return
            won=true
            local actor=null
            while ((actor=Entities.FindByClassname(actor,"player"))!=null)
                feedback(actor,"victory",0.0)
        },
        function OnGameEvent_map_transition(e) { victory() },
        function OnGameEvent_finale_win(e) { victory() },
        // One server timer is shared by all installed role packs.
        idleTimer = null,
        idleVisits = {},
        idleActive = false,
        idleNext = 0.0,
        function roomTick() {
            if (!idleActive || won) return
            local now=Time()
            local present={}
            local needs={}
            local waiting={}
            local actor=null
            while ((actor=Entities.FindByClassname(actor,"player"))!=null) {
                if (!actor.IsSurvivor() || actor.IsDead() || actor.IsDying()) continue
                local model=modelKey(actor)
                if (!(model in banks)) continue
                local owner=controller(actor)
                local trouble=owner!=null || down(actor)
                if (trouble) {
                    local due=actor in distress ? distress[actor].due : now
                    if (now>=due) {
                        feedback(actor,"help",5.0)
                        due=now+5.0
                    }
                    needs[actor] <- {due=due,owner=owner,model=model}
                }
                if (actor in pendingThanks && pendingThanks[actor].model==model) {
                    local saved=pendingThanks[actor]
                    if (now<saved.due) waiting[actor] <- saved
                    else if (!trouble && now-saved.due<2.0) {
                        feedback(actor,"thanks",3.0)
                        idleNext=now+3.0
                    }
                }
                if (!("idle" in banks[model])) continue
                // CHECKPOINT on the local nav area covers start and end safe rooms.
                local area=NavMesh.GetNearestNavArea(actor.GetOrigin(),80.0,true,true)
                if (area==null || !area.HasSpawnAttributes(2048)) continue
                local visit=(actor in idleVisits) ? idleVisits[actor] : null
                if (visit==null || visit.model!=model || now<visit.since) {
                    visit={model=model,since=now,count=0,pick=-1}
                    once("room:"+model,"safe room detected "+model)
                }
                present[actor] <- visit
                if (trouble || now<idleNext || actor in waiting) continue
                local elapsed=now-visit.since
                if (elapsed < 20.0+40.0*visit.count) continue
                local clips=banks[model].idle[0]
                if (!clips.len()) continue
                local pick=RandomInt(0,clips.len()-1)
                if (clips.len()>1 && pick==visit.pick)
                    pick=(pick+RandomInt(1,clips.len()-1))%clips.len()
                EmitSoundOn(clips[pick],actor)
                visit.pick=pick
                // A delayed first tick must not play both missed lines in succession.
                visit.count=1+((elapsed-20.0)/40.0).tointeger()
                idleNext=now+3.0
                printl("[BPStudio] idle="+visit.count+" after "+elapsed.tointeger()+"s -> "+clips[pick])
            }
            // Drop disconnected, dead and departed actors, including missed exit events.
            distress=needs
            pendingThanks=waiting
            idleVisits=present
        },
        function startRoomTimer() {
            if (idleTimer!=null && idleTimer.IsValid()) return
            local timer=SpawnEntityFromTable("info_target",{})
            if (timer==null || !timer.ValidateScriptScope()) {
                once("timer","safe room timer unavailable")
                return
            }
            timer.GetScriptScope().BPStudioIdleThink <- function() {
                local bp=::BPStudioAudioRC14
                try { bp.roomTick() }
                catch (err) { bp.once("idleError","safe room check failed: "+err) }
                return 0.5
            }
            AddThinkToEnt(timer,"BPStudioIdleThink")
            idleTimer=timer
        },
        function OnGameEvent_player_left_checkpoint(e) {
            if (!("userid" in e) || !e.userid) return
            local actor=GetPlayerFromUserID(e.userid)
            if (actor!=null && actor in idleVisits) delete idleVisits[actor]
        },
        function OnGameEvent_round_end(e) {
            idleActive=false
            idleVisits.clear()
            distress.clear()
            pendingThanks.clear()
        },
        function OnGameEvent_round_start(e) {
            won=false
            idleActive=true
            idleVisits.clear()
            distress.clear()
            pendingThanks.clear()
            idleNext=0.0
            pickupUntil.clear()
            previous.clear()
            last.clear()
            printl("[BPStudio] RC14 round_start")
            try { startRoomTimer() }
            catch (err) { once("timer","safe room timer failed: "+err) }
        },
        function play(id, action, delay) {
            once("event:"+action, "event=" + action)
            local actor = GetPlayerFromUserID(id)
            if (actor == null || !actor.IsSurvivor()) {
                once("actor:"+action, action + " missing survivor")
                return
            }
            local model = modelKey(actor)
            if (!(model in banks)) {
                once("skip:"+model, "no bank for " + model)
                return
            }
            // Older role packs have no adrenaline bank.
            if (action == "toss" && !("toss" in banks[model])) action = "shove"
            if (!(action in banks[model])) {
                once("missing:"+model+action, "missing " + action + " for " + model)
                return
            }
            local group = banks[model][action]
            local key = id.tostring() + ":" + action
            local now = Time()
            if (key in last && now >= last[key] && now-last[key] < delay) return
            local n = group.len()
            if (!n) return
            local pick = RandomInt(0,n-1)
            if (n > 1 && key in previous && pick == previous[key])
                pick = (pick + RandomInt(1,n-1)) % n
            previous[key] <- pick
            last[key] <- now
            local clips = group[pick]
            local sound = clips[RandomInt(0,clips.len()-1)]
            EmitSoundOn(sound,actor)
            once("emit:"+model+action, "emit=" + action + " -> " + sound)
        },
        function OnGameEvent_item_pickup(e) {
            if (!("userid" in e) || !("item" in e) || typeof e.item != "string") return
            local item = e.item.tolower()
            if (item.find("weapon_")==0) item=item.slice(7)
            if (!(item in pickupItems)) return
            local actor=GetPlayerFromUserID(e.userid)
            if (actor==null || !actor.IsSurvivor()) return
            local model=modelKey(actor)
            if (!(model in banks) || !("pickup" in banks[model])) return
            local now=Time()
            local id=e.userid
            if (id in pickupUntil && now<pickupUntil[id]) return
            local lines=banks[model].pickup
            local job=pickupItems[item]
            local key=id.tostring()+":pickup:"+job
            // First pickup plays the assigned line. Alternate with shared lines.
            local shared=("common" in lines) && (!(job in lines) ||
                          (key in previous && previous[key]==job))
            local pool=shared ? "common" : job
            if (!(pool in lines) || !lines[pool].len()) return
            local clips=lines[pool]
            local pick=RandomInt(0,clips.len()-1)
            local lastCommon=id.tostring()+":shared"
            if (shared && clips.len()>1 && lastCommon in previous && pick==previous[lastCommon])
                pick=(pick+RandomInt(1,clips.len()-1))%clips.len()
            local line=clips[pick]
            EmitSoundOn(line[0],actor)
            pickupUntil[id] <- now+line[1]/44100.0
            previous[key] <- pool
            if (shared) previous[lastCommon] <- pick
            once("pickup:"+model+job+pool,"pickup="+item+" -> "+line[0])
        },
        function OnGameEvent_adrenaline_used(e) {
            if ("userid" in e) play(e.userid,"adrenaline",0.65)
        },
        function OnGameEvent_defibrillator_used(e) {
            // Success only. userid is the rescuer, subject is the revived player.
            if ("userid" in e && "subject" in e && e.userid != e.subject)
                play(e.userid,"defib",2.5)
            queueThanks(e,"userid","subject",3.0)
        },
        function OnGameEvent_heal_begin(e) {
            if ("userid" in e) play(e.userid,"heal",2.5)
        },
        function OnGameEvent_revive_begin(e) {
            if ("userid" in e) play(e.userid,"heal",2.5)
        },
        function OnGameEvent_pills_used(e) {
            // subject swallowed the pills. userid may be a different player.
            local id=("subject" in e && e.subject) ? e.subject : ("userid" in e ? e.userid : 0)
            if (id) feedback(GetPlayerFromUserID(id),"pills",1.0)
        },
        function apologize(attacker,victim) {
            if (!attacker || !victim || attacker==victim) return
            local teammate=GetPlayerFromUserID(victim)
            if (teammate==null || !teammate.IsSurvivor()) return
            // Damage ticks and both events share one cooldown on the speaker.
            feedback(GetPlayerFromUserID(attacker),"apology",5.0)
        },
        function OnGameEvent_friendly_fire(e) {
            if ("attacker" in e && "victim" in e) apologize(e.attacker,e.victim)
        },
        function OnGameEvent_player_hurt(e) {
            if ("attacker" in e && "userid" in e && "dmg_health" in e && e.dmg_health>0)
                apologize(e.attacker,e.userid)
        },
        function OnGameEvent_entity_shoved(e) {
            if ("attacker" in e) play(e.attacker,"shove",0.65)
        },
        function OnGameEvent_player_shoved(e) {
            if ("attacker" in e) play(e.attacker,"shove",0.65)
        },
        function OnGameEvent_weapon_fire(e) {
            if (!("weapon" in e) || !("userid" in e)) return
            local item = e.weapon
            if (item == "molotov" || item == "weapon_molotov")
                play(e.userid,"fire",1.2)
            else if (item == "pipe_bomb" || item == "weapon_pipe_bomb" ||
                     item == "vomitjar" || item == "weapon_vomitjar")
                play(e.userid,"toss",0.65)
        }
    }
    local bp = ::BPStudioAudioRC14
    local world = Entities.FindByClassname(null,"worldspawn")
    local loaded = 0
    foreach (slot in ["teenangst","namvet","biker","manager","producer","mechanic","gambler","coach"]) {
        local data = {}
        try { IncludeScript("bpstudio/"+slot,data) } catch (err) { continue }
        if (!("clips" in data)) continue
        bp.banks["models/survivors/survivor_"+slot+".mdl"] <- data.clips
        foreach (action,groups in data.clips)
            foreach (group in groups)
                foreach (clip in group) {
                    local path=action=="pickup" ? clip[0] : clip
                    try {
                        if ("PrecacheSound" in getroottable()) PrecacheSound(path)
                        else world.PrecacheSound(path)
                        loaded++
                    } catch (err) { printl("[BPStudio] precache failed " + path + ": " + err) }
                }
    }
    printl("[BPStudio] RC14 banks=" + bp.banks.len() + " precached=" + loaded)
}
