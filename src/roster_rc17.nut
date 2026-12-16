// Per-player BP outfits. Only load numbered packs, never build a path from chat.
local bp=::BPStudioAudioRC17
bp.roster <- {}
bp.numbers <- []
bp.choices <- {}
bp.pendingModels <- {}
// The sound precache is shared with the map and every other addon. Trim the
// runtime manifest only, so events never request an intentionally skipped WAV.
bp.limitSounds <- function() {
    local target=640
    if (banks.len()<=4) return
    local share=(target/banks.len()).tointeger()
    local trimmed=0
    foreach (model,bank in banks) {
        local all={}
        foreach (kind,groups in bank) {
            if (kind=="lines") {
                foreach (line in groups) all[line[0]] <- true
            } else foreach (group in groups)
                foreach (clip in group) all[kind=="pickup" ? clip[0] : clip] <- true
        }
        if (all.len()<=share) continue
        local keep={}, small={}
        // First take of each action, then conversations, pickups and variants.
        foreach (kind,groups in bank) {
            if (kind=="lines" || kind=="pickup" || !groups.len() || !groups[0].len()) continue
            keep[groups[0][0]] <- true
        }
        if ("lines" in bank) {
            local lines={}
            foreach (key in ["gift","assist","plea","comfort","praise","depart","ready","cover",
                              "weak","faint","boss","horde","worry","why","wake","sleepy","alone"]) {
                if (key in bank.lines && keep.len()<share) keep[bank.lines[key][0]] <- true
            }
            foreach (key,line in bank.lines) {
                if (keep.len()<share) keep[line[0]] <- true
                if (line[0] in keep) lines[key] <- line
            }
            if (lines.len()) small.lines <- lines
        }
        if ("pickup" in bank) {
            local pickup={}
            foreach (job,clips in bank.pickup) {
                local selected=[]
                foreach (pair in clips) if (keep.len()<share) {
                    keep[pair[0]] <- true
                    selected.append(pair)
                }
                if (selected.len()) pickup[job] <- selected
            }
            if (pickup.len()) small.pickup <- pickup
        }
        foreach (kind,groups in bank) {
            if (kind=="lines" || kind=="pickup") continue
            local selected=[]
            foreach (group in groups) {
                local clips=[]
                foreach (path in group) {
                    if (keep.len()<share) keep[path] <- true
                    if (path in keep) clips.append(path)
                }
                if (clips.len()) selected.append(clips)
            }
            if (selected.len()) small[kind] <- selected
        }
        banks[model]=small
        trimmed++
    }
    if (trimmed) printl("[BPStudio] reduced banks="+trimmed+" max clips per bank="+share)
}
bp.loadRoster <- function(world) {
    for (local i=1;i<=32;i++) {
        local key="bpstudio_"+(i<10 ? "0" : "")+i
        local data={}
        try { IncludeScript("bpstudio/"+key,data) } catch (err) { continue }
        if (!("displayName" in data) || !("clips" in data)) continue
        // FastDL has a content-specific model path but a stable chat number.
        local asset=("assetKey" in data) ? data.assetKey : key
        local path="models/survivors/"+asset+".mdl"
        try {
            local index=world.PrecacheModel(path)
            if (index==null || index<=0) throw "no model index"
        } catch (err) {
            printl("[BPStudio] model unavailable "+path+" "+err)
            continue
        }
        roster[i] <- {title=data.displayName,path=path}
        numbers.append(i)
        if (data.clips.len()) banks[path] <- data.clips
        printl("[BPStudio] !bp "+i+" "+data.displayName+" -> "+path)
    }
}
bp.tell <- function(p,msg) {
    ClientPrint(p,3,"[BP] "+msg)
}
bp.showRoster <- function(p,page) {
    local pages=((numbers.len()+4)/5).tointeger()
    tell(p,"!bp 0 = 原模型  |  !bp 编号或名字  |  "+page+"/"+pages)
    for (local i=(page-1)*5;i<numbers.len() && i<page*5;i++) {
        local n=numbers[i]
        tell(p,"!bp "+n+"   "+roster[n].title)
    }
    if (page<pages) tell(p,"下一页 !bp +"+(page+1))
}
bp.applyModel <- function(p,id,n) {
    if (!free(p)) return false
    local current=p.GetModelName()
    local original=current
    if (id in choices) {
        original=choices[id].original
        // An expansion plugin can reassign the underlying survivor on spawn.
        if (modelKey(p).find("models/survivors/survivor_")==0) original=current
    }
    if (n==0 && !(id in choices)) return false
    local path=n==0 ? original : roster[n].path
    if (current!=path) {
        try { p.SetModel(path) }
        catch (err) {printl("[BPStudio] SetModel failed "+err);return false}
        if (modelKey(p)!=("models/survivors/"+split(path.tolower(),"/\\").top())) return false
    }
    if (n==0) delete choices[id]
    else choices[id] <- {number=n,original=original}
    if (id in pendingModels) delete pendingModels[id]
    if (p in actors) delete actors[p]
    if (p in pendingThanks) delete pendingThanks[p]
    if (p in replies) delete replies[p]
    return true
}
bp.OnGameEvent_player_say <- function(e) {
    if (!numbers.len() || !("userid" in e) || !("text" in e) || typeof e.text!="string") return
    local text=strip(e.text)
    if (text!="!bp" && text.find("!bp ")!=0) return
    local id=e.userid, p=GetPlayerFromUserID(id)
    if (p==null || !p.IsValid() || !gate("bp:"+id,0.75)) return
    if (text=="!bp") {showRoster(p,1);return}
    local arg=strip(text.slice(4))
    for (local page=1;page<=((numbers.len()+4)/5).tointeger();page++)
        if (arg=="+"+page) {showRoster(p,page);return}
    if (!free(p)) {tell(p,"请在幸存者可行动时选择");return}
    local n=arg=="0" ? 0 : -1
    foreach (k in numbers) if (arg==k.tostring() || (k<10 && arg=="0"+k)) n=k
    if (n<0) foreach (k in numbers) {
        if (arg!=roster[k].title) continue
        if (n>=0) {tell(p,"有重名角色，请用编号");return}
        n=k
    }
    if (n<0) {tell(p,"未找到角色，输入 !bp 查看列表");return}
    if (n==0 && !(id in choices)) {tell(p,"当前未选择 BP 角色");return}
    if (!applyModel(p,id,n)) {tell(p,"切换失败，请检查角色包");return}
    tell(p,n==0 ? "已恢复原模型" : "已选择 "+roster[n].title)
}
bp.scheduleModel <- function(id) {
    if (id in choices) pendingModels[id] <- {due=Time()+0.5,untilTime=Time()+8.0}
}
bp.OnGameEvent_player_spawn <- function(e) {
    if ("userid" in e) scheduleModel(e.userid)
}
bp.OnGameEvent_bot_player_replace <- function(e) {
    if ("player" in e) scheduleModel(e.player)
}
bp.OnGameEvent_player_disconnect <- function(e) {
    if (!("userid" in e)) return
    if (e.userid in choices) delete choices[e.userid]
    if (e.userid in pendingModels) delete pendingModels[e.userid]
}
bp.modelTick <- function() {
    if (!pendingModels.len() || !idleActive || won) return
    local ids=[]
    foreach (id,_ in pendingModels) ids.append(id)
    foreach (id in ids) {
        local entry=pendingModels[id]
        if (Time()<entry.due) continue
        if (Time()>entry.untilTime || !(id in choices)) {delete pendingModels[id];continue}
        local p=GetPlayerFromUserID(id)
        if (free(p)) applyModel(p,id,choices[id].number)
    }
}
