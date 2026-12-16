// scene_matrix.py prepends the same simulated engine used by events.nut.
actors=[null]
for (local i=1;i<=8;i++) actors.append(makeActor(i))
dofile("mapspawn_addon.nut")
dofile("director_base_addon.nut")
local bp=::BPStudioAudioRC17
assert(bp.banks.len()==8 && loads==cached.len())
local reset=function() {
    now+=200
    fired.clear()
    for (local i=1;i<=8;i++) actors[i]=makeActor(i)
    dispatch("round_start",{})
}
local step=function(delta) {
    now+=delta
    timerScope.BPStudioIdleThink()
    assert(!("sceneError" in bp.logged) && !("idleError" in bp.logged))
}
local expect=function(n,id,key) {
    local bank=bp.banks[bp.modelKey(actors[id])]
    local name=key in bank.lines ? bank.lines[key][0] : bank[key][0][0]
    assert(fired.len()==n && fired.top()==name && lastSpeaker==actors[id].GetModelName())
}
local waitLine=function(id) {step(bp.state(actors[id]).busy-now+0.1)}
// Force every low-frequency branch. This wrapper only observes successful calls.
local observed={}
local speakOriginal=bp.say
bp.say=function(p,key,ambient=false) {
    local ok=speakOriginal.call(this,p,key,ambient)
    if (ok) observed[key] <- true
    return ok
}
local chance=function(n) { ::RandomInt <- function(lo,hi){return hi==99 ? n : lo} }
for(local i=1;i<=8;i++) {
    local j=i%8+1
    reset()
    dispatch("give_weapon",{userid=i,recipient=i,weapon=15})
    dispatch("give_weapon",{userid=i,recipient=j,weapon=0})
    assert(!fired.len())
    dispatch("give_weapon",{userid=i,recipient=j,weapon=15})
    dispatch("weapon_given",{giver=i,userid=j,weapon=15})
    expect(1,i,"gift")
    waitLine(i)
    expect(2,j,"thanks")
    step(4)
    dispatch("pills_used",{userid=i,subject=j})
    expect(3,j,"pills")
    reset()
    dispatch("weapon_given",{giver=i,userid=j,weapon=23})
    actors[j].down=true
    waitLine(i)
    expect(2,j,"help")
    actors[j].down=false
    step(4)
    assert(fired.len()==2 && !bp.replies.len())
    reset()
    dispatch("give_weapon",{userid=i,recipient=j,weapon=15})
    actors[j].x=1200
    waitLine(i)
    assert(fired.len()==1 && !bp.replies.len())
    reset()
    dispatch("defibrillator_begin",{userid=i,subject=j})
    step(6)
    expect(1,i,"plea")
    dispatch("defibrillator_used",{userid=i,subject=j})
    expect(2,i,"defib")
    step(3.1)
    expect(3,j,"thanks")
    reset()
    dispatch("tank_killed",{attacker=i})
    expect(1,i,"tank")
    step(2.9)
    expect(2,i==1 ? 2 : 1,"praise")
    reset()
    dispatch("player_left_start_area",{userid=i})
    dispatch("player_left_start_area",{userid=j})
    expect(1,i,"depart")
    step(4)
    actors[i].hp=29
    step(0.5)
    step(5)
    expect(2,i,"weak")
    actors[i].hp=10
    step(0.5)
    step(4)
    expect(3,i,"faint")
    reset()
    dispatch("player_now_it",{userid=i})
    dispatch("player_now_it",{userid=i})
    expect(1,i,"bile")
    reset()
    dispatch("create_panic_event",{})
    dispatch("create_panic_event",{})
    expect(1,1,"horde")
}
reset()
bp.started=true
step(0.5)
for (local i=2;i<=8;i++) actors[i].dead=true
step(0.5)
step(5)
expect(1,1,"alone")
reset()
bp.started=true
actors[1].hp=27
actors[2].hp=10
actors[3].hp=20
step(1)
step(5)
expect(1,2,"faint")
actors[2].hp=55
step(0.5)
actors[2].hp=28
step(0.5)
expect(2,2,"weak")
reset()
actors[8].kind=8
dispatch("tank_spawn",{userid=8})
step(0.5)
step(22)
expect(1,1,"boss")
actors[8].hp=20
step(1)
step(20)
expect(2,1,"weakened")
reset()
bp.started=true
actors[1].x=1450
step(0.5)
step(11)
expect(1,1,"waitup")
waitLine(1)
expect(2,2,"gather")
// Force rare variants and choose the last eligible partner.
::RandomInt <- function(lo,hi){return hi}
reset()
actors[1].inside=actors[2].inside=true
step(0.5)
step(20)
expect(1,1,"hand")
waitLine(1)
expect(2,2,"agree")
reset()
actors[1].inside=actors[2].inside=true
step(0.5)
step(20)
actors[2].inside=false
waitLine(1)
expect(1,1,"hand")
reset()
dispatch("revive_begin",{userid=1,subject=2})
actors[2].down=true
dispatch("revive_end",{userid=1,subject=2})
waitLine(1)
expect(2,2,"help")
reset()
dispatch("defibrillator_used",{userid=1,subject=2})
step(3.1)
expect(2,2,"sleepy")
waitLine(2)
expect(3,2,"thanks")
reset()
bp.started=true
dispatch("item_pickup",{userid=2,item="pain_pills"})
dispatch("give_weapon",{userid=1,recipient=2,weapon=15})
dispatch("item_pickup",{userid=2,item="pain_pills"})
waitLine(1)
step(3)
expect(2,2,"thanks")
reset()
bp.started=true
actors[1].flags=2
step(0.5)
step(20)
step(40)
expect(1,1,"squat")
reset()
dispatch("give_weapon",{userid=1,recipient=2,weapon=15})
dispatch("round_end",{})
step(2)
assert(!bp.replies.len() && fired.len()==1)
reset()
chance(99)
dispatch("heal_begin",{userid=1,subject=2})
expect(1,1,"comfort")
reset()
dispatch("friendly_fire",{attacker=1,victim=2})
step(2.7)
expect(2,2,"why")
reset()
actors[2].down=true
dispatch("revive_begin",{userid=1,subject=2})
waitLine(1)
expect(3,3,"cover")
reset()
dispatch("player_left_start_area",{userid=1})
waitLine(1)
expect(2,2,"ready")
reset()
actors[8].kind=3
dispatch("player_death",{userid=8,attacker=1})
expect(1,1,"hunter")
reset()
for(local i=0;i<3;i++) dispatch("infected_death",{attacker=2,headshot=true})
expect(1,2,"boast")
reset()
bp.started=true
dispatch("item_pickup",{userid=2,item="first_aid_kit"})
step(1)
expect(1,2,"secret")
reset()
actors[8].kind=8
dispatch("tank_spawn",{userid=8})
step(0.5)
expect(1,1,"beckon")
actors[8].hp=15
step(20)
expect(2,1,"chance")
reset()
::EntIndexToHScript <- function(id) {return actors[id]}
actors[8].kind=7
dispatch("witch_spawn",{witchid=8})
step(0.5)
expect(1,1,"cute")
reset()
actors[1].inside=true
step(0.5)
step(20)
expect(1,1,"warmup")
step(40)
expect(2,1,"rest")
reset()
actors[1].down=true
dispatch("player_incapacitated",{userid=1})
expect(1,2,"worry")
step(0.1)
expect(2,1,"help")
actors[1].down=false
step(10)
actors[1].down=true
dispatch("player_incapacitated",{userid=1})
step(0.5)
actors[1].down=false
step(8)
expect(4,1,"unlucky")
reset()
bp.started=true
for (local i=0;i<66;i++) {
    actors[1].x=(i%2)*200
    step(0.5)
}
expect(1,1,"tired")
reset()
dispatch("finale_win",{})
expect(8,8,"farewell")
reset()
chance(0)
for(local i=0;i<3;i++) dispatch("player_hurt",{userid=1,dmg_health=5,attacker=0})
expect(1,1,"angry")
reset()
chance(99)
dispatch("player_hurt",{userid=1,dmg_health=5,attacker=0})
expect(1,1,"shock")
local rolls=[]
::RandomInt <- function(lo,hi){return hi==99 ? rolls.remove(0) : lo}
reset()
rolls=[99,0]
dispatch("player_hurt",{userid=1,dmg_health=5,attacker=0})
expect(1,1,"surprise")
foreach (choice in [["playful",99],["cheer",0,99,99],["rally",0,99,0]]) {
    reset()
    rolls=choice.slice(1)
    dispatch("create_panic_event",{})
    expect(1,1,choice[0])
}
foreach (choice in [["despair",99],["unsure",0,99]]) {
    reset()
    rolls=choice.slice(1)
    bp.started=true
    step(0.1)
    for(local i=2;i<=8;i++) actors[i].dead=true
    step(0.5)
    expect(1,1,choice[0])
}
reset()
rolls=[99,0]
dispatch("defibrillator_used",{userid=1,subject=2})
step(3.1)
expect(2,2,"wake")
foreach(i,key in ["explore","searchroom","curious"]) {
    reset()
    ::RandomInt <- function(lo,hi){return hi==99 ? 99 : i}
    dispatch("door_open",{userid=1,checkpoint=true})
    dispatch("door_open",{userid=1,checkpoint=false})
    expect(1,1,key)
}
foreach (key,_ in bp.banks[bp.modelKey(actors[1])].lines) {
    if (!(key in observed)) print("UNTESTED "+key+"\n")
    assert(key in observed)
}
chance(0)
// Two copies of each role. A slot number never identifies the speaker.
reset()
emittedBy.clear()
for (local i=1;i<=8;i++) {
    players.append(players[i])
    actors.append(makeActor(i+8))
}
for (local i=1;i<=16;i++) {
    dispatch("pills_used",{userid=i})
    dispatch("pills_used",{userid=i})
    expect(i,i,"pills")
    assert(emittedBy.top()==actors[i])
}
step(6)
dispatch("give_weapon",{userid=9,recipient=1,weapon=15})
assert(emittedBy.top()==actors[9])
waitLine(9)
assert(emittedBy.len()==18 && emittedBy.top()==actors[1])
dispatch("finale_win",{})
assert(emittedBy.len()==26)
players.resize(9)
actors.resize(9)
// Single installed role can speak to stock teammates but never borrow a voice.
local solo=bp.modelKey(actors[1])
bp.banks={ [solo]=bp.banks[solo] }
reset()
dispatch("give_weapon",{userid=1,recipient=2,weapon=15})
waitLine(1)
expect(1,1,"gift")
dispatch("give_weapon",{userid=2,recipient=1,weapon=15})
step(0.6)
expect(2,1,"thanks")
print("PASS\n")

// Independent roster test
local messages=[]
::ClientPrint <- function(who,where,msg) {
    assert(where==3)
    messages.append(msg)
}
players=[""]
actors=[null]
for (local id=1;id<=32;id++) {
    players.append("teenangst")
    actors.append(makeActor(id))
}
dofile("mapspawn_addon.nut")
dofile("director_base_addon.nut")
dispatch("round_start",{})
local studio=::BPStudioAudioRC17
assert(studio.roster.len()==32 && studio.banks.len()==31 && loads==31)
local chat=function(id,command) {
    now+=1.0
    dispatch("player_say",{userid=id,text=command})
}
chat(1,"!bp")
assert(messages.top().find("!bp +2")!=null)
chat(1,"!bp +2")
assert(messages[ messages.len()-2 ].find("角色 10")!=null)
chat(1,"!bp 同名")
assert(messages.top().find("重名")!=null && actors[1].custom==null)
chat(1,"!bp 33")
chat(1,"!bp ../../oops")
assert(actors[1].custom==null)
for (local id=1;id<=32;id++) {
    chat(id,id<3 ? "!bp "+id : "!bp 角色 "+id)
    local key="bpstudio_"+(id<10 ? "0" : "")+id
    assert(actors[id].custom=="models/survivors/"+key+".mdl")
    dispatch("pills_used",{userid=id})
    if (id!=32) assert(fired.top()=="bpstudio/"+key+"/pills_all_00.wav" && emittedBy.top()==actors[id])
}
assert(fired.len()==31)
for (local id=1;id<=32;id++) assert(actors[id].custom==studio.roster[id].path)
chat(9,"!bp 10")
chat(9,"!bp 0")
assert(studio.modelKey(actors[9])=="models/survivors/survivor_teenangst.mdl")
assert(studio.modelKey(actors[10])==studio.roster[10].path)
actors[9].down=true
chat(9,"!bp 09")
assert(!(9 in studio.choices))
actors[9].down=false
actors[10].custom=null
dispatch("player_spawn",{userid=10})
now+=1.0
timerScope.BPStudioIdleThink()
assert(actors[10].custom==studio.roster[10].path)
dispatch("player_disconnect",{userid=10})
assert(!(10 in studio.choices))
assert(!("modelError" in studio.logged))
print("PASS\n")
