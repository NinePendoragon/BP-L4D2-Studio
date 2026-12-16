// Run with Squirrel from a fixture directory containing both extracted script lists.
local fired = []
local lastSpeaker = null
local emittedBy = []
local cached = {}
local callbacks = null
local registrations = 0
local loads = 0
::GameEventCallbacks <- {}
local now = 1.0
local players = ["", "teenangst","coach","manager"]
::printl <- function(s) {print(s+"\n")}
::Time <- function() { return now }
::RandomInt <- function(lo,hi) {return lo}
::EmitSoundOn <- function(name,actor) {
    assert(name in cached)
    lastSpeaker = actor.GetModelName()
    emittedBy.append(actor)
    fired.append(name)
}
class Spot {
    x=0
    inside=false
    constructor(xx,ins){x=xx;inside=ins}
    function _sub(b){return Spot(x-b.x,false)}
    function Length(){return fabs(x.tofloat())}
}
local makeActor = function(id) {
    if (id == 0) return null
    return {inside=false,down=false,ledge=false,pin=null,kind=0,dead=false,dying=false,
             x=0,flags=0,hp=100,valid=true,custom=null,
             function SetModel(path) {custom=path},
             function GetOrigin() {return Spot(x,inside)},
             function GetHealth() {return hp},
             function GetMaxHealth() {return 100},
             function GetHealthBuffer() {return 0},
             function IsValid() {return valid},
             function IsDead() {return dead},
             function IsDying() {return dying},
             function IsIncapacitated() {return down},
             function IsSurvivor() {return kind==0},
             function GetZombieType() {return kind},
             function GetModelName() {
                 if (custom!=null) return custom
                 if (id==1) return "Models\\Survivors\\Survivor_TeenAngst.MDL"
                 return "models/survivors/survivor_"+players[id]+".mdl"
             } }
}
local actors=[null,makeActor(1),makeActor(2),makeActor(3)]
::GetPlayerFromUserID <- function(id) {return actors[id]}
::NetProps <- {
    function GetPropEntity(actor,key) {return actor.pin==key ? actors[3] : null},
    function GetPropInt(actor,key) {if(key=="m_fFlags") return actor.flags;assert(key=="m_isHangingFromLedge");return actor.ledge ? 1 : 0}
}
::NavMesh <- {function GetNearestNavArea(actor,limit,anyZ,los) {
    return {function HasSpawnAttributes(mask) {return mask==2048 && actor.inside}}
}}
local timerScope={}
local timers=0
::SpawnEntityFromTable <- function(name,kv) {
    assert(name=="info_target")
    timers++
    return {function IsValid() {return true},function ValidateScriptScope() {return true},
            function GetScriptScope() {return timerScope}}
}
::AddThinkToEnt <- function(ent,name) {assert(name in ent.GetScriptScope())}
::Entities <- {function FindByClassname(prev,name) {
    if (name=="player") {
        local i=(prev==null) ? 1 : actors.find(prev)+1
        return i<actors.len() ? actors[i] : null
    }
    return {function PrecacheSound(name) { loads++; cached[name] <- true },
            function PrecacheModel(name) {return 1}}
}}
::IncludeScript <- function(name,data) { dofile.call(data,name+".nut") }
::__CollectGameEventCallbacks <- function(scope) {
    registrations++
    foreach (key,fn in scope) {
        if (key.find("OnGameEvent_")!=0) continue
        local name=key.slice(12)
        if (!(name in ::GameEventCallbacks)) ::GameEventCallbacks[name] <- []
        ::GameEventCallbacks[name].append(scope.weakref())
    }
}
function dispatch(name,e) {
    foreach (scope in ::GameEventCallbacks[name]) scope["OnGameEvent_"+name](e)
}
dofile("mapspawn_addon.nut")
dofile("mapspawn_addon.nut")
assert(!::BPStudioAudioRC17.listening() && loads==cached.len())
local countAfterMap=loads
for (local i=1;i<=2;i++) {
    // ScriptMode_Init replaces the registry. Director sees one hook per VPK.
    ::GameEventCallbacks <- {}
    assert(!::BPStudioAudioRC17.listening())
    dofile("director_base_addon.nut")
    dofile("director_base_addon.nut")
    assert(::BPStudioAudioRC17.listening() && registrations==i)
    assert(loads==countAfterMap && "give_weapon" in ::GameEventCallbacks)
    foreach (handlers in ::GameEventCallbacks) assert(handlers.len()==1)
}
dispatch("round_start",{})
assert(!fired.len())
callbacks=::GameEventCallbacks.adrenaline_used[0]
assert(callbacks.banks.len()==2)
dispatch("heal_begin",{userid=1,subject=2})
assert(fired.len()==1 && fired.top().find("teenangst/heal_")!=null)
dispatch("player_shoved",{userid=1,attacker=2})
dispatch("entity_shoved",{attacker=2})
assert(fired.len()==2 && fired.top().find("coach/shove_")!=null)
dispatch("weapon_fire",{userid=3,weapon="molotov"})
dispatch("weapon_fire",{userid=1,weapon="other"})
dispatch("entity_shoved",{attacker=0})
assert(fired.len()==2)
foreach(id in [1,2]) {
    dispatch("weapon_fire",{userid=id,weapon="molotov"})
    local first=fired.top()
    assert(first.find(players[id]+"/fire_")!=null)
    now+=3
    dispatch("weapon_fire",{userid=id,weapon="molotov"})
    assert(fired.top()!=first)
}
assert(fired.len()==6)
// Only a completed injection by a mapped user plays the possession cry.
dispatch("weapon_fire",{userid=1,weapon="adrenaline"})
dispatch("adrenaline_used",{})
dispatch("adrenaline_used",{userid=0})
dispatch("adrenaline_used",{userid=3})
assert(fired.len()==6)
foreach(id in [1,2]) {
    dispatch("adrenaline_used",{userid=id})
    dispatch("adrenaline_used",{userid=id})
    assert(fired.len()==6+id)
    assert(fired.top()=="bpstudio/"+players[id]+"/adrenaline_all_00.wav")
}
now+=3
dispatch("adrenaline_used",{userid=1})
assert(fired.len()==9)
local coach=callbacks.banks["models/survivors/survivor_coach.mdl"]
delete coach.adrenaline
dispatch("adrenaline_used",{userid=2})
assert(fired.len()==9)
dispatch("heal_begin",{userid=2})
assert(fired.len()==10 && fired.top().find("coach/heal_")!=null)
now+=3
dispatch("revive_begin",{userid=1,subject=2})
assert(fired.len()==11 && fired.top().find("teenangst/scene_assist")!=null)
now+=3
dispatch("pills_used",{userid=2})
assert(fired.len()==12 && fired.top()=="bpstudio/coach/pills_all_00.wav")
foreach (item in ["pipe_bomb","weapon_pipe_bomb","vomitjar","weapon_vomitjar"]) {
    now+=3
    local count=fired.len()
    dispatch("weapon_fire",{userid=1,weapon=item})
    assert(fired.len()==count+1 && fired.top().find("teenangst/toss_")!=null)
}
now+=3
dispatch("weapon_fire",{userid=2,weapon="weapon_molotov"})
assert(fired.top().find("coach/fire_")!=null)
// Drive every real clip through the listener, including every fire skill.
local expected=["fireball","firespark","fireburner","scarletblow","flameimpact","volcanicrush"]
local choices=[]
::RandomInt <- function(lo,hi) {
    local value=choices.remove(0)
    assert(value>=lo && value<=hi)
    return value
}
foreach (id in [1,2]) {
    local pool=callbacks.banks["models/survivors/survivor_"+players[id]+".mdl"].fire
    assert(pool.len()==expected.len())
    for (local take=0;take<12;take++) {
        for (local offset=1;offset<=pool.len();offset++) {
            local j=(offset+1)%pool.len()
            local clips=pool[j]
            now+=2
            choices=[j,take%clips.len()]
            dispatch("weapon_fire",{userid=id,weapon="molotov"})
            assert(!choices.len() && fired.top()==clips[take%clips.len()])
            assert(fired.top().find("/fire_"+expected[j]+"_")!=null)
        }
    }
}
::RandomInt <- function(lo,hi) {return lo}
// A real pickup is different from firing, selecting or changing items.
local targets={sniper_military="bls",rifle_ak47="rbl",autoshotgun="pfm",shotgun_spas="lan"}
local baseCount=fired.len()
foreach(e in [{},{userid=1},{item="sniper_military"},{userid=1,item=null},
              {userid=3,item="rifle_ak47"},{userid=1,item="rifle"}])
    dispatch("item_pickup",e)
assert(fired.len()==baseCount)
foreach(item,job in targets) {
    local before=fired.len()
    now+=10
    dispatch("weapon_fire",{userid=1,weapon=item})
    assert(fired.len()==before)
    foreach(id in [1,2]) {
        dispatch("item_pickup",{userid=id,item=item})
        assert(fired.top()=="bpstudio/"+players[id]+"/pickup_"+job+"_00.wav")
        dispatch("item_pickup",{userid=id,item="weapon_"+item})
    }
    assert(fired.len()==before+2)
    local prev=null
    for(local pass=0;pass<2;pass++) {
        now+=10
        dispatch("item_pickup",{userid=1,item="weapon_"+item.toupper()})
        assert(fired.top().find("teenangst/pickup_common_")!=null && fired.top()!=prev)
        prev=fired.top()
        now+=10
        dispatch("item_pickup",{userid=1,item=item})
        assert(fired.top()=="bpstudio/teenangst/pickup_"+job+"_00.wav")
    }
}
dispatch("round_start",{})
dispatch("item_pickup",{userid=1,item="rifle_ak47"})
assert(fired.top()=="bpstudio/teenangst/pickup_rbl_00.wav")
// Only a successful defib can trigger the greeting; the rescuer speaks.
foreach (other in ["defibrillator_interrupted","defibrillator_used_fail"])
    assert(!(other in ::GameEventCallbacks))
local beforeDefib=fired.len()
foreach (e in [{},{userid=1},{subject=1},{userid=1,subject=1},{userid=3,subject=1},{userid=0,subject=1}])
    dispatch("defibrillator_used",e)
assert(fired.len()==beforeDefib)
foreach (id in [1,2]) {
    local e={userid=id,subject=3-id}
    dispatch("defibrillator_used",e)
    dispatch("defibrillator_used",e)
    assert(fired.len()==beforeDefib+id)
    assert(fired.top()=="bpstudio/"+players[id]+"/defib_all_00.wav")
    assert(lastSpeaker==GetPlayerFromUserID(id).GetModelName())
}
now+=4
dispatch("defibrillator_used",{userid=1,subject=3})
assert(fired.len()==beforeDefib+3 && fired.top()=="bpstudio/teenangst/defib_all_00.wav")
delete coach.defib
dispatch("defibrillator_used",{userid=2,subject=1})
assert(fired.len()==beforeDefib+3)
// A missing fire pool must never fall back to an unrelated voice.
local noFire=callbacks.banks["models/survivors/survivor_coach.mdl"]
noFire.ult <- noFire.fire
delete noFire.fire
local beforeTest=fired.len()
now+=3
dispatch("weapon_fire",{userid=2,weapon="molotov"})
assert(fired.len()==beforeTest)
callbacks.test()
assert(fired.len()==beforeTest+1 && fired.top()=="bpstudio/teenangst/adrenaline_all_00.wav")
// If no early hook ran, the director can still load the same banks.
::GameEventCallbacks <- {}
delete ::BPStudioAudioRC17
dofile("director_base_addon.nut")
dispatch("adrenaline_used",{userid=1})
assert(fired.len()==beforeTest+2 && fired.top()=="bpstudio/teenangst/adrenaline_all_00.wav")
// Check actual timer callbacks against cumulative safe-room deadlines.
dispatch("round_start",{})
local baseline=fired.len()
local startTime=now
local tick=function(t) {
    now=startTime+t
    assert(timerScope.BPStudioIdleThink()==0.5)
    assert(!("sceneError" in ::BPStudioAudioRC17.logged))
    assert(!("idleError" in ::BPStudioAudioRC17.logged))
}
actors[3].inside=true
tick(0)
tick(80)
assert(fired.len()==baseline)
actors[1].inside=true
tick(81)
tick(100.99)
assert(fired.len()==baseline)
tick(101)
assert(fired.len()==baseline+1 && fired.top().find("teenangst/idle_all_")!=null)
local firstIdle=fired.top()
tick(121)
tick(140.99)
assert(fired.len()==baseline+1)
tick(141)
assert(fired.len()==baseline+2 && fired.top()!=firstIdle)
tick(180.99)
assert(fired.len()==baseline+2)
tick(181)
tick(221)
assert(fired.len()==baseline+4)
tick(550)
tick(550.5)
assert(fired.len()==baseline+5)
baseline+=3
// Even a visit shorter than a poll interval must reset on exit.
dispatch("player_left_checkpoint",{userid=1})
tick(551)
tick(570)
assert(fired.len()==baseline+2)
tick(571)
assert(fired.len()==baseline+3)
actors[1].inside=false
tick(572)
actors[1].inside=true
tick(610)
tick(629)
assert(fired.len()==baseline+3)
actors[1].dead=true
tick(630)
actors[1].dead=false
tick(631)
tick(650)
assert(fired.len()==baseline+3)
actors[1].down=true
tick(651)
assert(fired.len()==baseline+4 && fired.top().find("/help_")!=null)
baseline++
actors[1].down=false
tick(652)
assert(fired.len()==baseline+3) // do not cover the help call
tick(654)
assert(fired.len()==baseline+4)
dispatch("round_end",{})
tick(800)
assert(fired.len()==baseline+4)
dispatch("round_start",{})
actors[2].inside=true
tick(801)
tick(821)
assert(fired.len()==baseline+5)
tick(824)
assert(fired.len()==baseline+6 && fired.top().find("coach/idle_all_")!=null)
tick(861)
tick(864)
assert(fired.len()==baseline+8)
tick(950)
assert(fired.len()==baseline+9)
assert(timers==2) // one per fresh root in this test, no duplication on restart
actors[1].inside=false
actors[2].inside=false
dispatch("round_start",{})
baseline=fired.len()
actors[3].kind=8
dispatch("player_death",{userid=3,attacker=1})
dispatch("player_death",{attacker=1})
dispatch("player_death",{userid=2,attacker=1})
dispatch("tank_killed",{userid=3,attacker=0})
assert(fired.len()==baseline)
dispatch("tank_killed",{userid=3,attacker=1})
dispatch("tank_killed",{userid=3,attacker=1})
assert(fired.len()==baseline+1 && fired.top().find("teenangst/tank_")!=null)
dispatch("witch_killed",{userid=2})
assert(fired.len()==baseline+2 && fired.top().find("coach/witch_")!=null)
for (local kind=1;kind<=6;kind++) {
    actors[3].kind=kind
    now+=3
    dispatch("player_death",{userid=3,attacker=1})
    dispatch("player_death",{userid=3,attacker=1})
    assert(fired.len()==baseline+2+kind && fired.top().find("teenangst/special_")!=null)
}
dispatch("map_transition",{})
dispatch("finale_win",{})
assert(fired.len()==baseline+10 && fired.top().find("coach/victory_")!=null)
dispatch("round_start",{})
actors[2].dead=true
dispatch("finale_win",{})
assert(fired.len()==baseline+11 && fired.top().find("teenangst/victory_")!=null)
actors[2].dead=false
dispatch("round_start",{})
baseline=fired.len()
local saved=actors[1]
saved.down=true
tick(1000)
assert(fired.len()==baseline+1 && fired.top().find("teenangst/help_")!=null)
local firstHelp=fired.top()
tick(1004.99)
dispatch("witch_killed",{userid=1})
assert(fired.len()==baseline+1)
tick(1005)
assert(fired.len()==baseline+2 && fired.top()==firstHelp && firstHelp=="bpstudio/teenangst/help_all_00.wav")
saved.down=false
dispatch("revive_success",{userid=2,subject=1})
dispatch("revive_success",{userid=2,subject=1})
tick(1006)
assert(fired.len()==baseline+3 && fired.top().find("teenangst/thanks_")!=null)
tick(1011)
assert(fired.len()==baseline+3)
local clock=1020
foreach (pair in [["m_pounceAttacker","pounce_stopped"],["m_tongueOwner","tongue_pull_stopped"],
                  ["m_tongueOwner","choke_stopped"],["m_jockeyAttacker","jockey_ride_end"],
                  ["m_carryAttacker","charger_pummel_end"]]) {
    baseline=fired.len()
    saved.pin=pair[0]
    tick(clock)
    if (pair[0]=="m_carryAttacker") saved.pin="m_pummelAttacker"
    tick(clock+2)
    assert(fired.len()==baseline+1 && fired.top().find("/help_")!=null)
    local hasRescuer=pair[1]=="charger_pummel_end" || pair[1]=="jockey_ride_end"
    dispatch(pair[1],hasRescuer ? {userid=3,rescuer=2,victim=1} : {userid=2,victim=1})
    saved.pin=null
    tick(clock+3)
    tick(clock+9)
    assert(fired.len()==baseline+2 && fired.top().find("teenangst/thanks_")!=null)
    clock+=10
}
baseline=fired.len()
saved.ledge=true
tick(1080)
saved.ledge=false
dispatch("revive_success",{userid=1,subject=1})
dispatch("jockey_ride_end",{userid=3,victim=1,rescuer=0})
dispatch("pounce_stopped",{userid=3,victim=1})
tick(1081)
assert(fired.len()==baseline+1 && fired.top().find("/help_")!=null)
dispatch("choke_stopped",{userid=2,victim=1})
saved.dead=true
tick(1082)
saved.dead=false
tick(1083)
assert(fired.len()==baseline+1)
dispatch("defibrillator_used",{userid=2,subject=1})
tick(1085)
assert(fired.len()==baseline+2 && fired.top().find("coach/defib_")!=null)
tick(1086)
assert(fired.len()==baseline+3 && fired.top().find("teenangst/thanks_")!=null)
dispatch("round_end",{})
saved.down=true
tick(1100)
assert(fired.len()==baseline+3)
dispatch("round_start",{})
saved.down=false
saved.pin="m_carryAttacker"
tick(1110)
actors[3].kind=6
dispatch("player_death",{userid=3,attacker=2})
saved.pin=null
tick(1111)
assert(fired.len()==baseline+5 && fired.top().find("coach/special_")!=null)
tick(1112)
assert(fired.len()==baseline+6 && fired.top().find("teenangst/thanks_")!=null)
dispatch("round_start",{})
baseline=fired.len()
assert(!("pills_used_fail" in ::GameEventCallbacks))
dispatch("pills_used",{})
dispatch("pills_used",{userid=1,subject=3})
dispatch("pills_used",{userid=2,subject=1})
dispatch("pills_used",{userid=2,subject=1})
assert(fired.len()==baseline+1 && fired.top()=="bpstudio/teenangst/pills_all_00.wav")
dispatch("pills_used",{userid=2,subject=0})
assert(fired.len()==baseline+2 && fired.top()=="bpstudio/coach/pills_all_00.wav")
baseline=fired.len()
foreach (e in [{},{victim=1},{attacker=1,victim=1},{attacker=0,victim=1},
               {attacker=1,victim=3},{attacker=3,victim=1}]) dispatch("friendly_fire",e)
dispatch("player_hurt",{attacker=1,userid=2,dmg_health=0})
dispatch("player_hurt",{attacker=1,userid=3,dmg_health=15})
dispatch("player_hurt",{attacker=1,userid=1,dmg_health=15})
assert(fired.len()==baseline)
dispatch("friendly_fire",{attacker=1,victim=2,guilty=2})
dispatch("player_hurt",{attacker=1,userid=2,dmg_health=5})
assert(fired.len()==baseline+1 && fired.top()=="bpstudio/teenangst/apology_all_00.wav")
dispatch("player_hurt",{attacker=2,userid=1,dmg_health=1})
dispatch("friendly_fire",{attacker=2,victim=1})
assert(fired.len()==baseline+2 && fired.top()=="bpstudio/coach/apology_all_00.wav")
now+=4.9
dispatch("friendly_fire",{attacker=1,victim=2})
assert(fired.len()==baseline+2)
now+=0.2
dispatch("friendly_fire",{attacker=1,victim=2})
assert(fired.len()==baseline+3)
now+=6
actors[1].down=true
dispatch("friendly_fire",{attacker=1,victim=2})
actors[1].down=false
actors[3].kind=0
dispatch("friendly_fire",{attacker=3,victim=1})
assert(fired.len()==baseline+3)
// Expanded servers can reuse the same role many times. Observe the actual
// recipient handle, since both the model name and the clip are identical.
local bp=::BPStudioAudioRC17
foreach (size in [9,12,16,24,32]) {
    actors=[null]
    players=[""]
    for (local id=1;id<=size;id++) {
        players.append(id%2==1 ? "teenangst" : "coach")
        actors.append(makeActor(id))
    }
    dispatch("round_start",{})
    bp.status()
    emittedBy.clear()
    for (local id=1;id<=size;id++) {
        dispatch("pills_used",{userid=id})
        dispatch("pills_used",{userid=id})
        assert(emittedBy.len()==id && emittedBy.top()==actors[id])
    }
    foreach (id in [1,9]) {
        dispatch("friendly_fire",{attacker=id,victim=2})
        dispatch("player_hurt",{attacker=id,userid=2,dmg_health=5})
        assert(emittedBy.top()==actors[id])
    }
    assert(emittedBy.len()==size+2)
    dispatch("round_start",{})
    emittedBy.clear()
    actors[1].down=actors[9].down=true
    tick(1200)
    tick(1200.5)
    tick(1205)
    tick(1205.5)
    assert(emittedBy.len()==4)
    foreach (i,id in [1,9,1,9]) assert(emittedBy[i]==actors[id])
    actors[1].down=actors[9].down=false
    dispatch("revive_success",{userid=2,subject=1})
    dispatch("revive_success",{userid=2,subject=9})
    tick(1206.5)
    assert(emittedBy.len()==6 && emittedBy[4]==actors[1] && emittedBy[5]==actors[9])
    tick(1210)
    dispatch("give_weapon",{userid=1,recipient=9,weapon=15})
    assert(emittedBy.len()==7 && emittedBy.top()==actors[1])
    local old=actors[9]
    old.valid=false
    actors[9]=makeActor(9)
    tick(1214)
    assert(emittedBy.len()==7 && !bp.replies.len() && !(old in bp.actors))
    dispatch("pills_used",{userid=9})
    assert(emittedBy.len()==8 && emittedBy.top()==actors[9])
    dispatch("map_transition",{})
    dispatch("finale_win",{})
    assert(emittedBy.len()==10)
    dispatch("round_start",{})
    emittedBy.clear()
    for (local id=1;id<=size;id++) actors[id].inside=true
    tick(1220)
    for (local i=0;i<size;i++) tick(1240+i*3)
    assert(emittedBy.len()==size)
    for (local id=1;id<=size;id++) assert(emittedBy.find(actors[id])!=null)
    assert(timers==2)
    print("Expanded team OK "+size+" survivors\n")
}
print("PASS drink pair on consumer, apology speaker and deduplication, short help, safe room 20s + 40s loop, Tank, Witch, specials, victory once, help every 5s, pin transitions, rescue thanks, room reset, stagger, defib success only, rescuer identity, 4 pickups, sharing, duplicate guard, all fire clips, two Director resets, late init, test probe, revive, pills, toss, two packs, adrenaline, old bank, actor selection, deduplication, cooldown, fire rotation, unrelated actors\n")
