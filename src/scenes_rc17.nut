// Included once, before the Director collects callbacks. All installed slots
// share these limits, but each participant speaks from their own voice bank.
local bp=::BPStudioAudioRC17
bp.actors <- {}
bp.replies <- {}
bp.events <- {}
bp.bosses <- {}
bp.started <- false
bp.available <- 0
bp.quietUntil <- 0.0
bp.resetScenes <- function() {
    actors.clear()
    if ("playing" in this) playing.clear()
    replies.clear()
    events.clear()
    bosses.clear()
    started=false
    available=0
    quietUntil=0.0
}
bp.rare <- function(percent) {return RandomInt(0,99)>=100-percent}
bp.gate <- function(key,seconds) {
    local now=Time()
    if (key in events && now<events[key]) return false
    events[key] <- now+seconds
    return true
}
bp.alive <- function(p) {
    return p!=null && p.IsValid() && p.IsSurvivor() && !p.IsDead() && !p.IsDying()
}
bp.free <- function(p) {return alive(p) && !down(p) && controller(p)==null}
bp.voiced <- function(p) {
    if (!alive(p)) return false
    local m=modelKey(p)
    return m in banks && "lines" in banks[m]
}
bp.state <- function(p) {
    local model=modelKey(p)
    if (!(p in actors) || actors[p].model!=model) {
        // More than one connected survivor may be using the same model.
        actors[p] <- {model=model,last={},previous={},pickupUntil=0.0,angryAt=0.0,boastAt=0.0,
            busy=0.0,serial=0,ambient=0.0,hit=0.0,loot=null,received=-1.0,
            hurt=0,hurtSince=0.0,low=false,critical=false,lastDown=null,repeatDown=false,
            far=null,crouch=null,travel=0.0,pos=null,combo=0,comboAt=0.0}
    }
    return actors[p]
}
bp.mark <- function(p,duration) {
    local s=state(p)
    s.serial++
    s.loot=null
    s.busy=Time()+duration
    if (s.busy>quietUntil) quietUntil=s.busy
}
bp.say <- function(p,key,ambient=false) {
    if (!idleActive || won || !voiced(p) || !free(p) || !voiceReady(p)) return false
    local s=state(p)
    local now=Time()
    if (ambient && (now<quietUntil || now<s.ambient || now<s.hit ||
                    p in pendingThanks || p in replies)) return false
    local lines=banks[s.model].lines
    if (!(key in lines)) return false
    local clip=lines[key]
    EmitSoundOn(clip[0],p)
    mark(p,clip[1]/44100.0+0.2)
    if (ambient) {
        s.ambient=now+18.0
        quietUntil=now+6.0
    }
    once("scene:"+s.model+key,"emit="+key+" -> "+clip[0])
    return true
}
bp.distance <- function(a,b) {
    return (a.GetOrigin()-b.GetOrigin()).Length()
}
bp.partner <- function(p,radius,room=false) {
    local list=[], other=null
    while ((other=Entities.FindByClassname(other,"player"))!=null) {
        if (other==p || !voiced(other) || !free(other)) continue
        if (room && !(other in idleVisits)) continue
        if (p!=null && distance(p,other)>radius) continue
        local s=state(other)
        if (Time()>=s.busy && !(other in replies) && !(other in pendingThanks)) list.append(other)
    }
    return list.len() ? list[RandomInt(0,list.len()-1)] : null
}
// A response belongs to one exchange. Cancel it if either handle changes,
// another line intervenes, the pair separates, or a rescue is needed.
bp.answer <- function(p,other,key,delay,room=false) {
    if (!voiced(p) || !free(p) || !free(other) || p==other || p in replies) return
    local s=state(p), o=state(other)
    if (s.busy>Time()+delay || other in pendingThanks || p in pendingThanks) return
    replies[p] <- {other=other,key=key,due=Time()+delay,from=s.serial,to=o.serial,
                   model=s.model,peer=o.model,room=room}
}
bp.deliverReplies <- function(now) {
    local next={}
    foreach (p,r in replies) {
        if (!free(p) || !free(r.other) || modelKey(p)!=r.model || modelKey(r.other)!=r.peer ||
            state(p).serial!=r.from || state(r.other).serial!=r.to ||
            p in pendingThanks || r.other in pendingThanks) continue
        if (r.room && (!(p in idleVisits) || !(r.other in idleVisits))) continue
        if (r.key!="gather" && distance(p,r.other)>(r.room ? 125 : 1000)) continue
        if (r.key=="cover" && (!("patient" in r) || !alive(r.patient) || !down(r.patient))) continue
        if (now<r.due) { next[p] <- r; continue }
        if (now>r.due+1.0 || now<state(p).busy) continue
        if (r.key!="thanks" && r.key!="cover" && distress.len()) continue
        if (r.room) idleNext=now+3.0
        if (r.key=="thanks") feedback(p,"thanks",3.0)
        else say(p,r.key)
    }
    replies=next
}
bp.OnGameEvent_revive_end <- function(e) {
    if (!("userid" in e) || !e.userid) return
    local rescuer=GetPlayerFromUserID(e.userid)
    foreach (p,r in replies) if (r.key=="cover" && r.other==rescuer) r.patient=null
}
bp.medicine <- function(giver,recipient,item) {
    if ((item!=15 && item!=23) || !giver || !recipient || giver==recipient) return
    local p=GetPlayerFromUserID(giver), target=GetPlayerFromUserID(recipient)
    if (!free(p) || !free(target) || !gate("give:"+giver+":"+recipient,2.0)) return
    local receiver=state(target)
    receiver.loot=null
    receiver.received=Time()
    local delay=say(p,"gift") ? state(p).busy-Time() : 0.5
    answer(target,p,"thanks",delay)
}
bp.OnGameEvent_weapon_given <- function(e) {
    if ("giver" in e && "userid" in e && "weapon" in e) medicine(e.giver,e.userid,e.weapon)
}
bp.OnGameEvent_give_weapon <- function(e) {
    if ("userid" in e && "recipient" in e && "weapon" in e) medicine(e.userid,e.recipient,e.weapon)
}
bp.OnGameEvent_defibrillator_begin <- function(e) {
    if ("userid" in e && "subject" in e && e.userid && e.subject && e.userid!=e.subject &&
        gate("plea:"+e.userid,2.5)) say(GetPlayerFromUserID(e.userid),"plea")
}
bp.leaveStart <- function(p) {
    if (!idleActive || started || !free(p)) return
    started=true
    if (!voiced(p)) p=partner(null,0)
    if (p==null) return
    if (say(p,"depart")) {
        local other=partner(p,700)
        if (other!=null && rare(30)) answer(other,p,"ready",state(p).busy-Time())
    }
}
bp.OnGameEvent_player_left_start_area <- function(e) {
    if ("userid" in e && e.userid) leaveStart(GetPlayerFromUserID(e.userid))
}
bp.OnGameEvent_create_panic_event <- function(e) {
    if (!idleActive || !gate("horde",55.0)) return
    local p=partner(null,0)
    if (p!=null) say(p,rare(10) ? "playful" : (rare(20) ? (rare(50) ? "cheer" : "rally") : "horde"),true)
}
bp.OnGameEvent_door_open <- function(e) {
    if (!("userid" in e) || !e.userid || ("checkpoint" in e && e.checkpoint)) return
    local p=GetPlayerFromUserID(e.userid)
    if (!voiced(p) || p in idleVisits || !gate("door",25.0) || !rare(25)) return
    local pool=["explore","searchroom","curious"]
    say(p,pool[RandomInt(0,2)],true)
}
bp.OnGameEvent_player_now_it <- function(e) {
    if ("userid" in e && e.userid && gate("bile:"+e.userid,12.0))
        say(GetPlayerFromUserID(e.userid),"bile")
}
bp.OnGameEvent_player_incapacitated <- function(e) {
    if (!("userid" in e) || !e.userid) return
    local p=GetPlayerFromUserID(e.userid)
    if (!alive(p)) return
    local s=state(p), now=Time()
    if (s.lastDown!=null && now-s.lastDown<1.0) return
    s.repeatDown=s.lastDown!=null && now-s.lastDown<90.0
    s.lastDown=now
    s.serial++
    local other=partner(p,700)
    if (other!=null && gate("concern",30.0)) say(other,"worry",true)
}
bp.OnGameEvent_infected_death <- function(e) {
    if (!("attacker" in e) || !e.attacker || !("headshot" in e)) return
    local p=GetPlayerFromUserID(e.attacker)
    if (!voiced(p)) return
    local s=state(p), now=Time()
    if (!e.headshot || now-s.comboAt>4.0) s.combo=0
    if (!e.headshot) return
    s.comboAt=now
    if (++s.combo>=3) {
        s.combo=0
        if (now>=s.boastAt) {
            s.boastAt=now+45.0
            if (rare(20)) say(p,"boast",true)
        }
    }
}
bp.OnGameEvent_tank_spawn <- function(e) {
    if (!("userid" in e) || !e.userid) return
    local p=GetPlayerFromUserID(e.userid)
    if (p!=null && !(p in bosses)) bosses[p] <- {tank=true,seen=false,weak=false}
}
bp.OnGameEvent_witch_spawn <- function(e) {
    if (!("witchid" in e) || !e.witchid || !rare(12)) return
    local p=EntIndexToHScript(e.witchid)
    if (p!=null) bosses[p] <- {tank=false,seen=false,weak=false}
}
bp.bossTick <- function(now) {
    local keep={}
    foreach (enemy,b in bosses) {
        if (!enemy.IsValid() || enemy.GetHealth()<=0) continue
        if (b.tank && (enemy.IsDead() || enemy.IsDying() || enemy.IsSurvivor() || enemy.GetZombieType()!=8)) continue
        local hp=enemy.GetHealth()
        local weak=b.tank && hp<=0.25*enemy.GetMaxHealth()
        if (b.seen && !weak) {keep[enemy] <- b; continue}
        local p=partner(enemy,b.tank ? 1200 : 500)
        if (p!=null && now>=quietUntil) {
            if (weak) b.weak=say(p,rare(35) ? "chance" : "weakened",true)
            else b.seen=say(p,b.tank ? (rare(12) ? "beckon" : "boss") : "cute",true)
        }
        if (!b.weak && (b.tank || !b.seen)) keep[enemy] <- b
    }
    bosses=keep
}
bp.hitReaction <- function(p) {
    if (!voiced(p) || !free(p)) return
    local s=state(p), now=Time()
    s.loot=null
    if (now-s.hurtSince>4.0) {s.hurt=0;s.hurtSince=now}
    s.hurt++
    s.serial++
    if (s.hurt>=3) {
        if (now>=s.angryAt && now>=s.busy && say(p,"angry")) s.angryAt=now+30.0
        s.hurt=0
    } else if (now>=s.hit && rare(12) && gate("shock",25.0))
        say(p,rare(50) ? "shock" : "surprise",true)
    s.hit=now+5.0
}
bp.idleVariant <- function(p,visit) {
    if (!voiced(p)) return false
    local friend=partner(p,110,true)
    if (visit.variant!="hand" && friend!=null && rare(12) && say(p,"hand",true)) {
        visit.variant="hand"
        answer(friend,p,"agree",state(p).busy-Time(),true)
        return true
    }
    if (!started && visit.count==0 && rare(20)) return say(p,"warmup",true)
    if (visit.variant!="rest" && rare(12) && say(p,"rest",true)) {
        visit.variant="rest"
        return true
    }
    return false
}
// Process threshold crossings together. Pick the lowest health, including
// temporary health, when several survivors are hurt in the same tick.
bp.healthTick <- function(team,now) {
    local speaker=null, lowest=31.0
    foreach (p in team) {
        if (!voiced(p) || p in idleVisits) continue
        local s=state(p), hp=p.GetHealth()
        if ("GetHealthBuffer" in p) hp+=p.GetHealthBuffer()
        else hp+=NetProps.GetPropFloat(p,"m_healthBuffer")
        if (hp>=45) s.low=false
        if (hp>=25) s.critical=false
        if (hp<=0 || hp>30 || (s.low && (hp>12 || s.critical))) continue
        s.low=true
        if (hp<=12) s.critical=true
        if (hp<lowest && now>=s.busy && !(p in pendingThanks)) {
            speaker=p
            lowest=hp
        }
    }
    if (speaker!=null && now>=quietUntil) say(speaker,lowest<=12 ? "faint" : "weak")
}
bp.playerTick <- function(p,team,now) {
    local s=state(p)
    local pos=p.GetOrigin()
    if (!free(p)) {
        s.pos=null
        s.loot=null
        s.far=null
        s.crouch=null
        return
    }
    if (p in idleVisits) {
        s.travel=0.0
        s.pos=null
        s.loot=null
        s.far=null
        s.crouch=null
        return
    }
    if (s.repeatDown && s.lastDown!=null && now-s.lastDown>7.0 && !(p in pendingThanks)) {
        s.repeatDown=false
        if (now-s.lastDown<60.0 && rare(25)) say(p,"unlucky",true)
    }
    if (!started) return
    if (s.loot!=null && now>=s.loot) {
        if (now-s.loot<1 && now>=quietUntil && gate("secret",90.0)) say(p,"secret",true)
        s.loot=null
    }
    if (s.pos!=null) {
        local travel=(pos-s.pos).Length()
        if (travel>3 && travel<220) s.travel+=travel
    }
    s.pos=pos
    if (s.travel>12500) {
        s.travel=0.0
        if (rare(30)) say(p,"tired",true)
    }
    if ((NetProps.GetPropInt(p,"m_fFlags") & 2)!=0) {
        if (s.crouch==null) s.crouch=now
        if (s.crouch>=0 && now-s.crouch>=20) {
            s.crouch=-1
            if (rare(30)) say(p,"squat",true)
        }
    } else s.crouch=null
    local nearest=null, gap=999999.0
    foreach (other in team) {
        if (other==p) continue
        local dist=distance(p,other)
        // A nearby teammate rules out separation regardless of the rest of the roster.
        if (dist<=1400) {s.far=null;return}
        if (dist<gap) {nearest=other; gap=dist}
    }
    if (nearest!=null && gap>1400) {
        if (s.far==null) s.far=now
        if (s.far>=0 && now-s.far>10) {
            s.far=-1
            if (gate("separated",75.0) && say(p,"waitup",true))
                answer(nearest,p,"gather",s.busy-now)
        }
    } else s.far=null
}
bp.sceneTick <- function() {
    if (!idleActive || won) return
    local now=Time()
    deliverReplies(now)
    local team=[], present={}, p=null
    while ((p=Entities.FindByClassname(p,"player"))!=null) {
        if (!alive(p)) continue
        present[p] <- true
        if (free(p)) team.append(p)
    }
    if (started) healthTick(team,now)
    bossTick(now)
    if (started && available>1 && team.len()==1 && gate("last",45.0)) {
        local key=rare(10) ? "despair" : (rare(25) ? "unsure" : "alone")
        say(team[0],key,true)
    }
    available=team.len()
    foreach (actor,_ in present) if (voiced(actor)) playerTick(actor,team,now)
    local gone=[]
    foreach (actor,_ in actors) if (!(actor in present)) gone.append(actor)
    foreach (actor in gone) delete actors[actor]
}
